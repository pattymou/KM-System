"""以合成邊界驗證去重、並行及確定性擷取；實際速度另由受控 DEV 診斷量測。"""
import time
import threading
import unittest
from dataclasses import replace
from unittest.mock import patch
from src.knowledge_access import AccessContext,AccessDenied,ResourceGrant,knowledge_scope
from src.km_permissions import Permissions
from src.zone_pages.facts import extract_fact
from src.zone_pages.tools import ToolExecutor,equipment_lookup
from src.zone_pages.planning import query_plan
from src.web_api.openai_compatible_client import RagBudget
from src.query_metrics import measurements,snapshot,stage
from tests.knowledge_access.test_authority import subject


class PerformanceSafety(unittest.TestCase):
    def test_manifest_revalidation_keeps_fresh_source_checks_and_end_revocation(self):
        calls=[];active=[True]
        def verify(p):calls.append('identity');return active[0]
        def resolve(p,key,revision):
            calls.append(key)
            if key=='second':active[0]=False
            return ResourceGrant(key,revision,'shared','',True,True,True,'current')
        c=AccessContext(subject(),verify,resolve,dependencies={('first','v1'),('second','v1')})
        with self.assertRaisesRegex(AccessDenied,'KM_SUBJECT_REVOKED'):c.revalidate()
        self.assertEqual(calls.count('identity'),2)
        self.assertIn('first',calls);self.assertIn('second',calls)

    def test_new_source_always_checks_identity_and_policy_no_ttl_cache(self):
        seen=[]
        def grant(p,k,r):seen.append('policy');return ResourceGrant(k,r,'shared','',True,True,True,'current')
        c=AccessContext(subject(),lambda p:seen.append('identity') or True,grant)
        c.require('doc','v1');c.require('doc','v1')
        self.assertEqual(seen,['identity','policy','identity','policy'])

    def test_revoked_source_and_generation_change_still_fail(self):
        granted=[ResourceGrant('doc','v1','shared','',True,True,True,'v1')]
        c=AccessContext(subject(),lambda p:True,lambda *a:granted[0]);c.require('doc','v1')
        granted[0]=replace(granted[0],policy_version='v2')
        with self.assertRaisesRegex(AccessDenied,'KM_SOURCE_GENERATION_CHANGED'):c.revalidate()
        granted[0]=replace(granted[0],source_allows=False)
        with self.assertRaisesRegex(AccessDenied,'KM_SOURCE_ACCESS_DENIED'):c.revalidate()

    def test_equipment_has_bounded_parallelism_order_and_complete_metrics(self):
        lock=threading.Lock();running=[0];peak=[0];auth=[]
        c=AccessContext(subject(),lambda p:auth.append(1) or True,lambda *a:None,permissions=Permissions(False,'user'))
        class Client:
            def equipment_search(self,p,q,*args):
                with lock:running[0]+=1;peak[0]=max(peak[0],running[0])
                time.sleep(.025)
                with lock:running[0]-=1
                if q=='Missing':return {'items':[],'hasMore':False}
                return {'items':[dict(equipmentId=q,equipmentName=q,model=None)],'hasMore':False}
            def equipment_status(self,p,q):
                if q=='Denied':raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED')
                return dict(equipmentId=q,equipmentName=q,model=None,isInUse=False,custodian='fixture',checkedAtUtc='2026-12-10T00:00:00Z')
        plan=query_plan('Alpha、Beta、Gamma目前有人使用嗎');plan['entities']=['Alpha','Beta','Missing','Denied']
        with knowledge_scope(c),measurements():
            executor=ToolExecutor(plan,RagBudget());result=equipment_lookup(plan,executor,Client());metrics=snapshot()
        self.assertEqual([r['query'] for r in result['results']],plan['entities'])
        self.assertEqual([r['status'] for r in result['results']],['ok','ok','empty','denied'])
        self.assertEqual(result['status'],'partial');self.assertGreater(peak[0],1);self.assertLessEqual(peak[0],3)
        self.assertEqual(metrics['equipment_search']['calls'],4);self.assertEqual(metrics['equipment_status']['calls'],3)
        self.assertEqual(len(auth),2)  # one fresh check at each empty-manifest batch boundary

    def test_equipment_central_revocation_is_global_not_partial_success(self):
        active=[True];c=AccessContext(subject(),lambda p:active[0],lambda *a:None,permissions=Permissions(False,'user'))
        class Client:
            def equipment_search(self,*args):active[0]=False;return {'items':[],'hasMore':False}
        plan=query_plan('Alpha目前有人使用嗎')
        with knowledge_scope(c),self.assertRaisesRegex(AccessDenied,'KM_SUBJECT_REVOKED'):
            equipment_lookup(plan,ToolExecutor(plan,RagBudget()),Client())

    def test_pool_does_not_expand_tool_or_model_budget(self):
        c=AccessContext(subject(),lambda p:True,lambda *a:None,permissions=Permissions(False,'user'))
        plan=query_plan('Alpha目前有人使用嗎');executor=ToolExecutor(plan,RagBudget())
        with knowledge_scope(c):
            for _ in range(4):executor.call('equipment_search',{'query':'Alpha'},lambda:None)
            with self.assertRaisesRegex(AccessDenied,'KM_TOOL_BUDGET_EXCEEDED'):executor.call('equipment_search',{'query':'Alpha'},lambda:None)


class ExactFacts(unittest.TestCase):
    def passage(self,entity='ALPHA',value='3 m',**changes):
        return dict(content='Resource: '+entity+'\nConnection: AP -> receiver; clear path '+value,
                    source_reference={'document_id':'fixture','version':2},evidence_kind='document_fact',**changes)

    def test_exact_resource_property_quote_and_original_reference(self):
        p=self.passage();r=extract_fact('ALPHA模擬環境直視路徑距離是多少？',[p])
        self.assertEqual(r['candidates'][0]['quote'],'clear path 3 m');self.assertIn('[S1]',r['answer'])
        self.assertEqual(r['method'],'exact_resource_property')
        self.assertIsNone(extract_fact('ALPHA模擬環境直視路徑距離是多少？',[self.passage('NALPHA')]))

    def test_conflict_uncertainty_range_multiple_values_and_wrong_property_fall_back(self):
        q='ALPHA模擬環境直視路徑距離是多少？'
        for passages in [[self.passage(),self.passage(value='5 m')],
                         [self.passage(),self.passage(value='unknown')],
                         [self.passage(value='3 m to 5 m')],
                         [{**self.passage(),'content':'Resource: ALPHA\nConnection: cable length 2 m; clear path 3 m'}],
                         [{**self.passage(),'content':'Resource: ALPHA\nConnection: example clear path 3 m'}],
                         [{**self.passage(),'content':'Resource: ALPHA\nCaution: clear path 3 m'}],
                         [{**self.passage(),'content':'Resource: ALPHA\nConnection: no clear path 3 m'}],
                         [{**self.passage(),'content':'Resource: ALPHA\nConnection: cable length 3 m'}]]:
            with self.subTest(passages=passages):self.assertIsNone(extract_fact(q,passages))

    def test_complex_questions_missing_provenance_and_other_dimensions_fall_back(self):
        for q in ['比較ALPHA與BETA距離是多少？','ALPHA操作流程與距離是多少？','ALPHA延遲是多少？','距離是多少？']:
            self.assertIsNone(extract_fact(q,[self.passage()]))
        for change in [{'source_reference':None},{'evidence_kind':'graph_association'},{'content':'Resource: ALPHA\nConnection: clear path 3 ms'}]:
            self.assertIsNone(extract_fact('ALPHA距離是多少？',[{**self.passage(),**change}]))
