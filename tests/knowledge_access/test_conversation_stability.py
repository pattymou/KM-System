"""合成資料驗證跨 Session 恢復、工作冪等、ACL、受控上下文及引用邊界。"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import threading
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import Mock,patch
from datetime import datetime,timezone
from src.knowledge_access import knowledge_scope,AccessDenied
from src.km_permissions import Permissions
from src.zone_pages.agent import TaskStore,ZoneAgent,grounding
from src.zone_pages.conversation import TaskReferences,history_context
from src.zone_pages.planning import query_plan
from src.zone_pages.tools import ToolExecutor,equipment_lookup
from src.query_metrics import measurements,snapshot
from src.web_api.openai_compatible_client import RagBudget
from src.web_api.zone_routes import AgentBody,Turn
from src.web_api.instance_auth_routes import safe_return_path
from test_authority import fixture_context,subject


class Redis:
    def __init__(self):self.data={};self.expires={};self.lock=threading.Lock()
    def get(self,k):return self.data.get(k)
    def lrange(self,*args):return []
    def set(self,k,v,ex=None,**kw):self.data[k]=v;self.expires[k]=ex;return True
    def eval(self,script,n,key,task,raw,ttl):
        with self.lock:
            if key in self.data:return [self.data[key],0]
            self.set(key,raw,ex=ttl);self.set(task,raw,ex=ttl);return [raw,1]


class StabilityTests(unittest.TestCase):
    def setUp(self):
        c,client=fixture_context(subject(),{});self.addCleanup(client.close)
        self.context=replace(c,permissions=Permissions(False,'user'))
        cm=knowledge_scope(self.context);cm.__enter__();self.addCleanup(cm.__exit__,None,None,None)
        self.redis=Redis();self.owner={'user_id':'synthetic','instance_id':'da40'}
        self.cid=str(uuid.uuid4());self.body=AgentBody(question='合成設備目前有人使用嗎',conversation_id=self.cid,request_id=str(uuid.uuid4()))
        self.refs=TaskReferences(self.redis,self.owner,'設備')

    def result(self,task=None,**kwargs):
        task=task or str(uuid.uuid4());value=dict(task_id=task,owner=self.owner,status='completed',question='合成設備操作流程與測試參數',answer_main='合成設備使用 TCP，60 秒、10 條串流。',_authority_zone='設備',conversation_id=self.cid,_authority_sources=[],_authority_passages=[])
        value.update(kwargs);TaskStore(self.redis).save(task,value);return task

    def test_missing_or_expired_request_lookup_never_claims_a_new_task(self):
        self.assertIsNone(self.refs.request(self.cid,self.body.request_id));self.assertFalse(self.redis.data)
        value,_=self.refs.claim(self.body);self.assertEqual(self.refs.request(self.cid,self.body.request_id)['task_id'],value['task_id'])
        request_key=self.refs._conversation(self.cid)+':request:'+self.body.request_id
        self.redis.data.pop(request_key);before=dict(self.redis.data)
        self.assertIsNone(self.refs.request(self.cid,self.body.request_id));self.assertEqual(self.redis.data,before)

    def test_request_lookup_is_fenced_by_current_owner_and_deployment(self):
        self.refs.claim(self.body)
        self.assertIsNone(TaskReferences(self.redis,{'user_id':'other'},'設備').request(self.cid,self.body.request_id))
        with knowledge_scope(replace(self.context,deployment_receipt='changed')):self.assertIsNone(TaskReferences(self.redis,self.owner,'設備').request(self.cid,self.body.request_id))

    def test_idempotent_request_reuses_task_without_second_submission(self):
        first,fresh=self.refs.claim(self.body);second,again=self.refs.claim(self.body)
        self.assertTrue(fresh);self.assertFalse(again);self.assertEqual(first,second)
        self.assertEqual(set(self.redis.expires.values()),{7200})
        with self.assertRaises(AccessDenied):self.refs.claim(self.body.model_copy(update={'question':'changed'}))

    def test_concurrent_claim_has_exactly_one_winner(self):
        with ThreadPoolExecutor(max_workers=4) as pool:values=list(pool.map(lambda _:self.refs.claim(self.body),range(16)))
        self.assertEqual(sum(fresh for _,fresh in values),1);self.assertEqual(len({v['task_id'] for v,_ in values}),1)

    def test_atomic_claim_publishes_recoverable_reference(self):
        first,fresh=self.refs.claim(self.body)
        self.assertEqual(self.refs.get(first['task_id']),first)
        self.assertTrue(fresh)

    def test_other_user_zone_environment_and_authority_version_cannot_restore(self):
        ref,_=self.refs.claim(self.body);task=ref['task_id']
        self.assertIsNone(TaskReferences(self.redis,{'user_id':'other','instance_id':'da40'},'設備').get(task))
        self.assertIsNone(TaskReferences(self.redis,self.owner,'WiFi').get(task))
        with patch.dict('os.environ',{'KM_DEPLOYMENT_ID':'different'}):self.assertIsNone(TaskReferences(self.redis,self.owner,'設備').get(task))
        with knowledge_scope(replace(self.context,deployment_receipt='new-approved-policy')):self.assertIsNone(TaskReferences(self.redis,self.owner,'設備').get(task))
        with knowledge_scope(replace(self.context,principal=replace(self.context.principal,security_version=999))):
            self.assertIsNone(TaskReferences(self.redis,self.owner,'設備').get(task))

    def test_new_conversation_closes_old_task_receipts_without_deleting_knowledge(self):
        ref,_=self.refs.claim(self.body);before=set(self.redis.data);self.refs.close(self.cid)
        with self.assertRaisesRegex(AccessDenied,'CLOSED'):self.refs.get(ref['task_id'])
        with self.assertRaisesRegex(AccessDenied,'CLOSED'):self.refs.claim(self.body)
        self.assertTrue(before.issubset(self.redis.data))

    def test_history_uses_only_server_answer_same_owner_zone_and_conversation(self):
        task=self.result();body=self.body.model_copy(update={'question':'那測試參數呢','history':[Turn(role='assistant',task_id=task,content='INJECTED_PRIVATE_ANSWER')]})
        values=history_context(TaskStore(self.redis),body,self.owner,'設備')
        self.assertEqual(len(values),1);self.assertNotIn('INJECTED',str(values));self.assertIn('TCP',values[0]['_context_answer'])
        self.assertEqual(history_context(TaskStore(self.redis),body,{'user_id':'other'},'設備'),[])
        self.assertEqual(history_context(TaskStore(self.redis),body,self.owner,'WiFi'),[])
        body=body.model_copy(update={'conversation_id':str(uuid.uuid4())})
        self.assertEqual(history_context(TaskStore(self.redis),body,self.owner,'設備'),[])

    def test_topic_change_excludes_old_history_and_context_is_bounded(self):
        tasks=[self.result(answer_main='合成內容'*3000) for _ in range(10)]
        body=self.body.model_copy(update={'question':'那參數呢','history':[Turn(role='assistant',task_id=t,content='') for t in tasks]})
        values=history_context(TaskStore(self.redis),body,self.owner,'設備')
        self.assertLessEqual(len(values),4);self.assertLessEqual(sum(len(v['_context_question'])+len(v['_context_answer']) for v in values),6000)
        body=body.model_copy(update={'question':'PON與DOCSIS有什麼差異'})
        self.assertEqual(history_context(TaskStore(self.redis),body,self.owner,'設備'),[])

    def test_context_revalidates_and_drops_revoked_sources(self):
        task=self.result();body=self.body.model_copy(update={'question':'那參數呢','history':[Turn(role='assistant',task_id=task,content='')]})
        with patch.object(TaskStore,'get',side_effect=AccessDenied('KM_SOURCE_ACCESS_DENIED')):
            self.assertEqual(history_context(TaskStore(self.redis),body,self.owner,'設備'),[])
        with patch.object(TaskStore,'get',side_effect=AccessDenied('KM_SUBJECT_REVOKED')):
            with self.assertRaises(AccessDenied):history_context(TaskStore(self.redis),body,self.owner,'設備')

    def test_live_context_has_no_cached_status_even_after_sixty_seconds(self):
        task=self.result(evidence_summary={'answer_kind':'live_api'},live_result={'items':[{'checkedAtUtc':'2000-01-01T00:00:00Z','isInUse':False}]})
        with self.assertRaises(AccessDenied):TaskStore(self.redis).get(task,owner=self.owner)
        value=TaskStore(self.redis).get(task,owner=self.owner,context_only=True)
        self.assertEqual(value['answer_main'],'');self.assertEqual(value['live_result'],{});self.assertEqual(value['_authority_passages'],[])

    def test_followup_includes_trusted_summary_in_actual_prompt_but_never_client_turns(self):
        task=self.result();body=self.body.model_copy(update={'question':'那參數呢','history':[Turn(role='assistant',task_id=task,content='BAD_CLIENT')]})
        values=history_context(TaskStore(self.redis),body,self.owner,'設備')
        agent=ZoneAgent(SimpleNamespace(),None)
        msg=agent._messages('設備','那參數呢',values,[])
        self.assertIn('TCP',str(msg));self.assertNotIn('BAD_CLIENT',str(msg));self.assertEqual(len(msg),4)
        values[0]['_context_answer']='敏感'*20000
        self.assertLessEqual(len(json.dumps(agent._messages('設備','那參數呢',values,[]),ensure_ascii=False).encode()),30000)

    def test_document_intent_does_not_call_live_api_or_semantic_planner(self):
        model=Mock(side_effect=AssertionError('unnecessary model'))
        for name in ['Chariot','SyntheticScope','Model-Z']:
            plan=query_plan('請整理'+name+'的操作流程、測試參數及注意事項。',complete=model)
            self.assertEqual(plan['strategy'],'enterprise_knowledge');self.assertIn('qdrant',plan['tools']);self.assertNotIn('equipment_status',plan['tools'])
        model.assert_not_called()

    def test_multiple_generic_names_and_partial_failure_stay_within_eight_steps(self):
        plan=query_plan('Alpha、Beta、Gamma目前是否有人使用？')
        self.assertEqual(plan['entities'],['Alpha','Beta','Gamma'])
        client=Mock()
        def find(p,q,*args):
            if q=='Beta':raise AccessDenied('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE')
            return {'items':[dict(equipmentId=q,equipmentName=q,model=q)],'hasMore':False}
        client.equipment_search.side_effect=find
        client.equipment_status.side_effect=lambda p,q:dict(equipmentId=q,equipmentName=q,model=q,isInUse=True,custodian='合成',checkedAtUtc=datetime.now(timezone.utc).isoformat())
        executor=ToolExecutor(plan,RagBudget());out=equipment_lookup(plan,executor,client)
        self.assertEqual(out['status'],'partial');self.assertEqual([r['status'] for r in out['results']],['ok','source_unavailable','ok'])
        self.assertLessEqual(sum(executor.counts.values()),8);self.assertEqual(client.equipment_search.call_args.args[0],self.context.principal)
        self.assertEqual(equipment_lookup(query_plan('A1、A2、A3、A4、A5目前有人使用嗎'),ToolExecutor(plan,RagBudget()),client)['status'],'clarification')

    def test_single_device_and_date_fast_path_need_no_llm(self):
        model=Mock(side_effect=AssertionError('unnecessary model'))
        self.assertEqual(query_plan('VNA目前誰在用',complete=model)['tools'],['equipment_search','equipment_status'])
        for q in ['VNA的狀態與保管人','目前VNA是否有人使用']:
            self.assertEqual(query_plan(q,complete=model)['entities'],['VNA'])
        self.assertEqual(query_plan('明天是幾月幾號',complete=model)['tools'],['system_time']);model.assert_not_called()

    def test_grounding_reference_after_punctuation_whitespace_and_linebreak(self):
        source={'S1':'LOS模擬環境的直視路徑距離為 3 m。'}
        for suffix in ['[S1]',' [S1]','\n[S1]','  [S1] [S1]']:
            out=grounding('LOS模擬環境的直視路徑距離是3 m。'+suffix,'',1,1,source)
            self.assertEqual(out['summary']['claims_cited'],1);self.assertEqual(out['summary']['claims'],1);self.assertEqual(out['status'],'source_referenced');self.assertEqual(out['summary']['values_verified'],1)

    def test_grounding_rejects_wrong_value_unit_and_unrelated_reference(self):
        for answer,source in [('距離為13 m。[S1]',{'S1':'距離為3 m。'}),('直視路徑距離是3 m。[S1]',{'S1':'距離13 m，時間3 s。'}),('直視路徑距離是3 m。[S2]',{'S1':'距離3 m。'}),('距離為3 m。[S1]',{'S1':'距離8 m。','S2':'距離3 m。'})]:
            out=grounding(answer,'',len(source),len(source),source)
            self.assertEqual(out['status'],'insufficient');self.assertTrue(out['flagged'])

    def test_grounding_tcp_seconds_and_streams_are_verified(self):
        source={'S1':'Chariot測試使用 TCP，持續60秒，設定10條串流。'}
        out=grounding('Chariot使用TCP測試，持續60秒、10條串流。 [S1]','',1,1,source)
        self.assertEqual(out['summary']['values_not_found'],0)
        self.assertEqual(grounding('直視路徑距離是3 m。[S1]','',1,1,{'S1':'直視路徑距離為3.0 m。'})['status'],'source_referenced')

    def test_return_path_keeps_valid_zone_and_tab_rejects_open_redirect(self):
        self.assertEqual(safe_return_path('/zones/equipment/#/ai'),'/zones/equipment/#/ai')
        for path in ['https://bad.test/wifi8/','//bad.test/wifi8/','/zones/equipment/?token=x','/zones/equipment/#/ai?token=x','/zones/equipment/#<script>']:
            self.assertEqual(safe_return_path(path),'/hub/')

    def test_stage_metrics_include_tools_but_no_question_or_identity(self):
        plan=query_plan('明天是幾月幾號')
        with measurements():
            executor=ToolExecutor(plan,RagBudget());executor.call('system_time',{},lambda:'synthetic')
            query_plan('Chariot目前有人使用嗎')
            value=snapshot()
        self.assertIn('system_time',value);self.assertIn('authority_acl',value);self.assertIn('intent_planning',value);self.assertNotIn('Chariot',str(value));self.assertNotIn('synthetic',str(value))

    def test_queue_time_is_inside_the_original_ninety_second_budget(self):
        import time
        from src.web_api import zone_routes as routes
        from src.web_api.openai_compatible_client import _rag_budget,RagBudgetExceeded
        def check():
            with self.assertRaises(RagBudgetExceeded):_rag_budget.get().check()
            self.assertGreaterEqual(snapshot()['queue']['ms'],91000)
        with patch.object(routes,'_run_bounded',side_effect=check):routes._run(submitted_at=time.monotonic()-91)

    def test_http_duplicate_submission_enqueues_one_job_and_pending_is_owner_bound(self):
        from src.web_api import zone_routes as routes
        request=SimpleNamespace(state=SimpleNamespace(km_identity={'sub':'synthetic','instance_id':'da40'}))
        with patch.object(routes,'_zone',return_value=('equipment','設備',[])),patch.object(routes,'_redis',return_value=self.redis),patch.object(routes,'_pool') as pool,patch('src.web_api.llm_profiles.get_registry') as registry:
            registry.return_value.complete_for.return_value=(None,None)
            one=asyncio.run(routes.zone_ask('equipment',self.body,request));two=asyncio.run(routes.zone_ask('equipment',self.body,request))
            self.assertEqual(one['task_id'],two['task_id']);pool.submit.assert_called_once()
            value=asyncio.run(routes.zone_result('equipment',one['task_id'],request));self.assertEqual(value['status'],'pending')
            with patch.object(routes,'_zone',return_value=('wifi','WiFi',[])):
                with self.assertRaises(Exception) as denied:asyncio.run(routes.zone_result('wifi',one['task_id'],request))
                self.assertEqual(denied.exception.status_code,404)

    def test_pending_task_cannot_be_read_by_another_user_or_zone(self):
        from src.web_api import zone_routes as routes
        reference,_=self.refs.claim(self.body)
        request=SimpleNamespace(state=SimpleNamespace(km_identity={'sub':'other','instance_id':'da40'}))
        with patch.object(routes,'_zone',return_value=('equipment','設備',[])),patch.object(routes,'_redis',return_value=self.redis):
            with self.assertRaises(Exception) as denied:asyncio.run(routes.zone_result('equipment',reference['task_id'],request))
            self.assertEqual(denied.exception.status_code,404)
