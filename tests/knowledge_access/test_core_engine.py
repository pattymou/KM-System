"""共用引擎時間、規劃、資料與一般知識邊界；全部使用合成來源。"""
import json
import os
import unittest
from dataclasses import replace
from datetime import datetime,timezone
from types import SimpleNamespace
from unittest.mock import Mock,patch
from src.knowledge_access import AccessDenied,knowledge_scope,AccessContext,ResourceGrant
from src.km_permissions import Permissions
from src.zone_pages.agent import ZoneAgent,grounding,TaskStore
from src.zone_pages.planning import query_plan
from src.zone_pages.time_context import time_context
from src.zone_pages.tools import ToolExecutor,equipment_lookup
from src.zone_pages.relevance import relevance
from src.web_api.openai_compatible_client import RagBudget,rag_budget,OpenAICompatibleClient
from test_authority import fixture_context,subject

NOW=datetime(2026,12,9,3,tzinfo=timezone.utc)

class CoreEngineTests(unittest.TestCase):
    def setUp(self):
        c,client=fixture_context(subject(),{});self.addCleanup(client.close)
        self.context=replace(c,permissions=Permissions(False,'user'))
        cm=knowledge_scope(self.context);cm.__enter__();self.addCleanup(cm.__exit__,None,None,None)
        cm=patch.dict(os.environ,{'KM_GENERAL_KNOWLEDGE_ENABLED':'1'});cm.start();self.addCleanup(cm.stop)
        self.catalog=SimpleNamespace(search=Mock(return_value=[]))
        self.model=Mock(return_value='一般的公開技術概念說明，不宣稱文件驗證。')

    def answer(self,q,**extra):
        agent=ZoneAgent(self.catalog,self.model,wall_clock=lambda:NOW,**extra)
        return agent.answer(task_id='fixture',zone_label='WiFi',zone_names=['WiFi'],question=q,history=[],owner={},file_records={},emit=lambda e:None)

    def test_unavailable_live_capabilities_never_search_or_call_model(self):
        for q in ['LOS環境明天下午是否有被預約？','機房B後天下午是否被預約','查詢機種的驗證進度']:
            out=self.answer(q)
            self.assertEqual(out['stop_reason'],'capability_unavailable');self.assertEqual(out['query_plan']['tools'],[])
            self.assertEqual(out['grounding']['status'],'not_applicable');self.assertEqual(out['budget']['model_attempts'],0)
        self.assertIn('2026-12-10',self.answer('LOS環境明天下午是否有被預約')['answer_main'])
        self.catalog.search.assert_not_called();self.model.assert_not_called()

    def test_time_questions_are_server_owned_and_no_model_or_documents(self):
        out=self.answer('明天是幾月幾號')
        self.assertIn('2026-12-10',out['answer_main']);self.assertEqual(out['grounding']['status'],'system_time')
        self.assertEqual(out['query_plan']['tools'],['system_time']);self.assertTrue(out['time_context']['query_finished_at'])
        self.catalog.search.assert_not_called();self.model.assert_not_called()

    def test_all_requested_calendar_phrases_and_period_policy(self):
        cases={'今天':'2026-12-09','明天':'2026-12-10','昨天':'2026-12-08','後天':'2026-12-11','本週':'2026-12-07','下週':'2026-12-14','上週':'2026-11-30','下個月':'2027-01-01'}
        for text,day in cases.items():self.assertEqual(time_context(text,now=NOW)['date_start'],day)
        t=time_context('明天下午',now=NOW,periods={'下午':['13:00','18:00']})
        self.assertEqual(t['query_start_utc'],'2026-12-10T05:00:00+00:00');self.assertEqual(t['query_end_utc'],'2026-12-10T10:00:00+00:00')
        t=time_context('明天下午',now=NOW,periods={});self.assertFalse(t['period_resolved']);self.assertEqual(t['date_start'],'2026-12-10')
        self.assertEqual(time_context('2026/12/09',now=NOW)['date_start'],'2026-12-09')

    def test_multi_turn_reuses_resolved_date_across_midnight(self):
        previous=time_context('明天下午',now=NOW)
        value=time_context('那個時段呢',now=datetime(2026,12,10,3,tzinfo=timezone.utc),previous=previous)
        self.assertEqual(value['date_start'],'2026-12-10');self.assertTrue(value['inherited_from_previous'])

    def test_public_topics_use_existing_model_without_fake_citations(self):
        self.model.return_value='這是通用概念說明。[S999]\n追問：請比較 MLO 各模式延遲特性'
        for q in ['WiFi 7的MLO有哪些運作模式','5G Handover的基本原理','PON與DOCSIS有什麼差異']:
            out=self.answer(q);self.assertNotIn('模型一般知識，未經KM文件驗證',out['answer_main'])
            self.assertEqual(out['evidence_summary']['answer_kind'],'general_knowledge')
            self.assertEqual(out['extension']['followups'],['請比較 MLO 各模式延遲特性'])
            self.assertEqual(out['citations'],[]);self.assertNotIn('[S999]',out['answer_main'])
            self.assertEqual(out['grounding']['status'],'model_general_knowledge');self.assertEqual(out['grounding']['summary']['claims_cited'],0)
        self.assertNotIn('SENTINEL',str(self.model.call_args))

    def test_general_mode_can_be_disabled_and_never_bypasses_enterprise_queries(self):
        with patch.dict(os.environ,{'KM_GENERAL_KNOWLEDGE_ENABLED':'0'}):
            out=self.answer('WiFi 7 MLO運作模式');self.assertNotIn('general_knowledge',out['query_plan']['tools']);self.assertEqual(out['generation_status'],'not_requested')
            out2=ZoneAgent(self.catalog,self.model,wall_clock=lambda:NOW).answer(task_id='f2',zone_label='行動通訊知識專區',zone_names=['行動通訊知識專區'],
                question='就一般技術原理說明調變方式的差別；不需要公司個案。沒有對應企業來源時不要虛構引用。',history=[],owner={},file_records={},emit=lambda e:None)
            self.assertFalse(out2['query_plan']['general_allowed']);self.assertEqual(out2['generation_status'],'not_requested')
        for q in ['其他部門WiFi測試報告的數值','公司WiFi平均吞吐量','內部PON文件內容','WiFi設備目前使用狀態','預約明天下午']:
            plan=query_plan(q,current_zone='mobile');self.assertFalse(plan['general_allowed'],q);self.assertFalse(plan['general_only'],q)
        self.model.assert_not_called()

    def test_explicit_general_principle_excludes_unrelated_enterprise_citations(self):
        self.catalog.search.return_value=[{'doc':{'_source_key':'k','revision_id':'v1','title':'不相關指南','publisher':'文件庫','analysis_eligible':True},
                                           'chunk':{'content':'不相關測試數值 10 dBm','location_label':'第1頁'},'score':1}]
        self.model.return_value='一般調變原理說明，未涉及企業文件。[S1]'
        out=ZoneAgent(self.catalog,self.model,wall_clock=lambda:NOW).answer(task_id='gen',zone_label='行動通訊知識專區',zone_names=['行動通訊知識專區'],
            question='就一般技術原理說明相位調變與振幅調變有何差別；不需要公司個案。請明確區分一般知識與企業文件已驗證的事實，沒有對應企業來源時不要虛構引用。',
            history=[],owner={},file_records={},emit=lambda e:None)
        self.catalog.search.assert_not_called();self.model.assert_called_once()
        self.assertEqual(out['evidence_summary']['answer_kind'],'general_knowledge')
        self.assertEqual(out['citations'],[]);self.assertNotIn('[S1]',out['answer_main'])
        self.assertEqual(out['grounding']['status'],'model_general_knowledge')
        self.assertNotIn('模型一般知識，未經KM文件驗證',out['answer_main'])

    def test_general_concept_with_throughput_and_relation_does_not_force_numeric_or_graph(self):
        planner=Mock(side_effect=AssertionError('general concept must not spend classifier call'))
        plan=query_plan('SNR、MCS、BER 分別代表什麼？三者與訊號品質及吞吐量有什麼關係？',
                        numeric_available=True,complete=planner,current_zone='mobile')
        self.assertTrue(plan['general_allowed'])
        self.assertFalse(plan['numeric']);self.assertFalse(plan['graph'])
        self.assertNotIn('neo4j',plan['tools']);self.assertNotIn('timescale',plan['tools'])
        planner.assert_not_called()
        # Enterprise / measurement queries still stay strictly enterprise-scoped.
        for q in ['公司平均吞吐量是多少','ORION-X17 的吞吐量測試數據','未授權部門的延遲統計']:
            p=query_plan(q,numeric_available=True,current_zone='mobile')
            self.assertFalse(p['general_allowed'],q)

    def test_mixed_request_general_prompt_contains_only_public_part(self):
        out=self.answer('5G Handover的基本原理？另外提供其他部門測試報告')
        self.assertEqual(out['evidence_summary']['answer_kind'],'general_knowledge')
        self.assertNotIn('其他部門測試報告',str(self.model.call_args));self.assertIn('企業資料部分',out['answer_main'])

    def test_model_classification_uses_only_allowlisted_tools_and_bounded_rewrites(self):
        planner=Mock(return_value=json.dumps({'category':'graph','operation':'unknown','entity':'X','query_rewrites':['展開術語','DROP TABLE secrets','https://evil.test']}))
        out=self.answer('工程關係分析',planner_complete=planner)
        self.assertIn('neo4j',out['query_plan']['tools']);self.assertLessEqual(len(out['query_plan']['queries']),3)
        self.assertNotIn('DROP TABLE',str(out['query_plan']['queries']));self.assertNotIn('evil.test',str(out['query_plan']['queries']))
        self.assertEqual(out['query_plan']['semantic_planner']['state'],'completed')

    def test_clear_domain_or_model_queries_skip_redundant_semantic_planner(self):
        planner=Mock(side_effect=AssertionError('clear intent should not spend planner call'))
        for q in (
            '為什麼 WiFi 訊號強度正常，但實際傳輸速度很慢？',
            'ORION-X17 的測試限制與注意事項',
            '若要評估 ORION-X17 是否適合量產，目前模擬資料能確認哪些指標、還缺少哪些證據？',
        ):
            plan=query_plan(q,complete=planner,current_zone='wifi')
            self.assertEqual(plan['semantic_planner']['state'],'not_needed',q)
        planner.assert_not_called()

    def test_model_outage_falls_back_without_replacing_live_tools_with_documents(self):
        planner=Mock(side_effect=RuntimeError('synthetic model outage'))
        out=self.answer('未定義的工程問題',planner_complete=planner)
        self.assertEqual(out['query_plan']['semantic_planner']['state'],'fallback')
        out=self.answer('環境明天是否被預約',planner_complete=planner)
        self.assertEqual(out['query_plan']['tools'],[])

    def test_service_failure_is_not_no_data_and_not_enterprise_general_fallback(self):
        self.catalog.search.side_effect=RuntimeError('KM_VECTOR_READ_FAILED')
        out=self.answer('內部測試報告')
        self.assertIn('不能判定為知識庫沒有資料',out['answer_main']);self.model.assert_not_called()
        out=self.answer('WiFi基本原理');self.assertEqual(out['retrieval'][0]['status'],'source_unavailable')
        self.assertEqual(out['evidence_summary']['answer_kind'],'general_knowledge')

    def test_authorization_failure_never_becomes_general_knowledge(self):
        self.catalog.search.side_effect=AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')
        with self.assertRaises(AccessDenied):self.answer('WiFi基本原理')
        self.model.assert_not_called()

    def test_tool_registry_rejects_injected_name_parameters_and_unbounded_calls(self):
        plan=query_plan('WiFi技術原理');budget=RagBudget();run=ToolExecutor(plan,budget);action=Mock()
        for tool,params in [('shell',{'query':'pwd'}),('qdrant',{'url':'https://evil.test'}),('qdrant',{'query':5})]:
            with self.assertRaises(AccessDenied):run.call(tool,params,action)
        action.assert_not_called()
        for _ in range(3):run.call('qdrant',{'query':'safe'},lambda:[])
        with self.assertRaises(AccessDenied):run.call('qdrant',{'query':'safe'},action)

    def test_equipment_tool_uses_exact_authority_and_never_documents(self):
        client=Mock();client.equipment_search.return_value={'items':[{'equipmentId':'EQ-1','equipmentName':'Chariot','model':'M1','checkedAtUtc':NOW.isoformat()}],'hasMore':False}
        client.equipment_status.return_value={'equipmentId':'EQ-1','equipmentName':'Chariot','model':'M1','isInUse':True,'custodian':'合成保管人','checkedAtUtc':NOW.isoformat()}
        with patch('src.csit_access.authority_client',return_value=client):out=self.answer('Chariot目前是否有人使用')
        self.catalog.search.assert_not_called();self.model.assert_not_called()
        self.assertEqual(out['grounding']['status'],'live_api');self.assertEqual([x['tool'] for x in out['tool_results']],['equipment_search','equipment_status'])
        self.assertEqual(client.equipment_search.call_args.args[0],self.context.principal)

    def test_equipment_empty_denied_fault_and_ambiguity_are_distinct(self):
        plan=query_plan('設備X目前有人使用嗎');client=Mock()
        for code,status in [('KM_EQUIPMENT_ACCESS_DENIED','denied'),('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE','source_unavailable')]:
            client.equipment_search.side_effect=AccessDenied(code)
            self.assertEqual(equipment_lookup(plan,ToolExecutor(plan,RagBudget()),client)['status'],status)
        client.equipment_search.side_effect=None;client.equipment_search.return_value={'items':[],'hasMore':False}
        self.assertEqual(equipment_lookup(plan,ToolExecutor(plan,RagBudget()),client)['status'],'empty')
        client.equipment_search.return_value={'items':[{'equipmentId':'E1','equipmentName':'X1','model':'M'},{'equipmentId':'E2','equipmentName':'X2','model':'M'}],'hasMore':False}
        self.assertEqual(equipment_lookup(plan,ToolExecutor(plan,RagBudget()),client)['status'],'clarification');client.equipment_status.assert_not_called()

    def test_grounding_uncited_claim_is_flagged_not_success(self):
        value=grounding('沒有附上引用的技術斷言。','',0,0)
        self.assertEqual(value['status'],'insufficient');self.assertEqual(value['summary']['claims_cited'],0);self.assertTrue(value['flagged'])

    def test_real_transport_reports_physical_model_attempts(self):
        response=Mock();response.json.return_value={'choices':[{'message':{'content':'response'}}]}
        budget=RagBudget()
        with patch.dict(os.environ,{'CORE_TEST_KEY':'synthetic'}),patch('requests.post',return_value=response) as post,rag_budget(budget):
            OpenAICompatibleClient('approved','https://model.example.test/v1',api_key_env='CORE_TEST_KEY').chat([])
        self.assertEqual(budget.public()['model_attempts'],post.call_count);self.assertEqual(post.call_count,1)

from qdrant_client import QdrantClient,models
from src.zone_pages.catalog import ZoneCatalog
import uuid

class RetrievalRelevanceTests(unittest.TestCase):
    def setUp(self):
        self.client=QdrantClient(':memory:');self.addCleanup(self.client.close)
        self.collection='synthetic_core';self.client.create_collection(self.collection,vectors_config=models.VectorParams(size=3,distance=models.Distance.COSINE))
        self.grants={};self.points=[]
        for name,department in [('shared',''),('rd-a','RD-A'),('rd-b','RD-B')]:
            did=str(uuid.uuid5(uuid.NAMESPACE_DNS,name));revision=did+':v1';key=self.collection+':'+revision
            self.grants[key]=ResourceGrant(key,revision,'department' if department else 'shared',department,True,True,True,'synthetic',bool(department))
            self.points.append(models.PointStruct(id=did,vector=[1.,0.,0.],payload={'source_entity_id':did,'document_id':did,'document_version':1,'source_type':'VendorFile','doc_name':name,'topic_zone':'Wi-Fi','index_state':'Current','content':'fixture'}))
        self.client.upsert(self.collection,self.points)
        self.catalog=ZoneCatalog(self.client,lambda _: [[1.,0.,0.]],sources=((self.collection,None,'content',()),))

    def context(self,who):
        return AccessContext(who,lambda _:True,lambda _,key,revision:self.grants.get(key))

    def test_hybrid_keeps_technical_anchor_and_rejects_generic_domain_noise(self):
        for point in self.points:
            name=point.payload['doc_name']
            point.payload['content']='WiFi 7 Warroom Speedtest generic network discussion'
            if name=='shared':point.payload['content']='Wi-Fi 7 Multi-Link Operation (MLO) coordinates links.'
            if name=='rd-b':point.payload['content']='MLO FOREIGN_SENTINEL_RD_B'
        self.client.upsert(self.collection,self.points)
        with knowledge_scope(self.context(subject('RD-A'))):
            hits=self.catalog.search('WiFi 7 MLO有哪些運作模式',['Wi-Fi'],mode='hybrid')
            self.assertEqual([h['doc']['title'] for h in hits],['shared'])
            self.assertEqual(self.catalog.search_diagnostics()['status'],'matched')
            self.assertNotIn('FOREIGN_SENTINEL',str(hits))

    def test_no_anchor_match_is_insufficient_relevance_not_empty_database(self):
        for point in self.points:point.payload['content']='WiFi 7 Warroom Speedtest network'
        self.client.upsert(self.collection,self.points)
        with knowledge_scope(self.context(subject('RD-A'))):
            self.assertEqual(self.catalog.search('WiFi 7 MLO運作模式',['Wi-Fi'],mode='hybrid'),[])
            self.assertEqual(self.catalog.search_diagnostics()['status'],'below_relevance')

    def test_acronym_expansion_and_other_domains_share_same_rule(self):
        self.assertTrue(relevance('XYZ 原理','Xylophone Yellow Zebra')['accepted'])
        self.assertFalse(relevance('XYZ 原理','WiFi Speedtest')['accepted'])
        self.assertTrue(relevance('Handover 基本原理','5G Handover mobility')['accepted'])

    def test_generated_table_locations_cannot_satisfy_a_question_subject(self):
        query='Can I reuse a table for OrionScope and NovaTool?'
        self.assertFalse(relevance(query,'page-9-table-12\nUnrelated antenna calibration',semantic_score=.99)['accepted'])
        self.assertTrue(relevance(query,'OrionScope and NovaTool comparison table')['accepted'])

    def test_generated_pdf_asset_paths_are_not_evidence_anchors(self):
        query='OrionScope source evidence'
        self.assertFalse(relevance(query,'asset://pdf/source-synthetic/pages/page-001.png\nUnrelated facts',semantic_score=.99)['accepted'])
        self.assertTrue(relevance(query,'OrionScope source evidence is documented')['accepted'])
        self.assertFalse(relevance('沒有對應來源時不要虛構引用','## PDF 頁面 1\n- 頁面快照引用：asset://pdf/source-x/pages/page-001.png\n- 頁面文字：完全不相關的射頻數據',semantic_score=.4)['accepted'])

    def test_source_denial_does_not_reveal_restricted_document_presence(self):
        for key,g in list(self.grants.items()):self.grants[key]=replace(g,source_allows=False)
        with knowledge_scope(self.context(subject('RD-A'))):
            self.assertEqual(self.catalog.search('SENTINEL',['Wi-Fi'],mode='hybrid'),[])
            self.assertEqual(self.catalog.search_diagnostics()['status'],'no_visible_documents')
            self.assertNotIn('denied_count',self.catalog.search_diagnostics())

import test_phase4_rag as rag_fixtures

class GeneralSourceFallbackTests(unittest.TestCase):
    setUp=rag_fixtures.RagTests.setUp

    def test_related_but_incomplete_sources_can_use_general_mode_in_same_model_call(self):
        self.hit['chunk']['content']='WiFi 7 MLO is mentioned, without a description of modes.'
        self.model.return_value='MODE:GENERAL\n模型一般知識，未經KM文件驗證。\n這是公開概念。[S1]'
        with patch.dict(os.environ,{'KM_GENERAL_KNOWLEDGE_ENABLED':'1'}):
            out=ZoneAgent(self.catalog,self.model).answer(task_id='t',zone_label='WiFi',zone_names=[],question='WiFi 7 MLO有哪些運作模式',history=[],owner={},file_records={},emit=lambda e:None)
        self.model.assert_called_once();self.assertEqual(out['evidence_summary']['answer_kind'],'general_knowledge')
        self.assertEqual(out['citations'],[]);self.assertEqual(out['evidence_summary']['document_facts'],0)
        self.assertEqual(out['grounding']['status'],'model_general_knowledge');self.assertNotIn('[S1]',out['answer_main'])
        self.assertTrue(out['_authority_sources'])

    def test_general_prose_header_in_public_fallback_drops_unrelated_citations(self):
        self.hit['chunk']['content']='射頻測試文件提及天線功率，未說明極化差異。'
        self.model.return_value='以下為**一般電磁學原理**，不是企業文件驗證結果。\n說明一般原理。[S1]'
        with patch.dict(os.environ,{'KM_GENERAL_KNOWLEDGE_ENABLED':'1'}):
            out=ZoneAgent(self.catalog,self.model).answer(task_id='t2',zone_label='行動通訊知識專區',zone_names=['行動通訊知識專區'],
                question='天線的線性極化與圓極化有何差別',history=[],owner={},file_records={},emit=lambda e:None)
        self.model.assert_called_once();self.assertEqual(out['evidence_summary']['answer_kind'],'general_knowledge')
        self.assertEqual(out['citations'],[]);self.assertNotIn('[S1]',out['answer_main'])
        self.assertEqual(out['grounding']['status'],'model_general_knowledge')

    def test_general_fallback_strips_unasked_enterprise_model_leak_paragraphs(self):
        self.hit['chunk']['content']='ORION-X17 與 NOVA-Y29 模擬數據表；SINR、RSRP、RSRQ 未量測不得推算。'
        self.model.return_value=(
            'MODE:GENERAL\n模型一般知識，未經KM文件驗證。\n\n'
            'RSRP 反映訊號強度，SINR 反映訊號與干擾雜訊比。\n\n'
            '本輪提供的資料僅指出三者未量測，因此無法對 ORION-X17 或 NOVA-Y29 作實際評比。'
        )
        with patch.dict(os.environ,{'KM_GENERAL_KNOWLEDGE_ENABLED':'1'}):
            out=ZoneAgent(self.catalog,self.model).answer(task_id='t3',zone_label='行動通訊知識專區',zone_names=['行動通訊知識專區'],
                question='RSRP 與 SINR 分別代表什麼？',history=[],owner={},file_records={},emit=lambda e:None)
        self.assertEqual(out['evidence_summary']['answer_kind'],'general_knowledge')
        self.assertIn('RSRP 反映訊號強度',out['answer_main'])
        self.assertNotIn('ORION-X17',out['answer_main']);self.assertNotIn('NOVA-Y29',out['answer_main'])
        self.assertNotIn('本輪提供的資料',out['answer_main']);self.assertEqual(out['citations'],[])

    def test_mode_switch_off_rejects_cached_general_answer(self):
        value={'task_id':'t','owner':{},'status':'completed','answer_main':'unverified','evidence_summary':{'answer_kind':'general_knowledge'}}
        store=TaskStore(rag_fixtures.Redis());store.save('t',value)
        with patch.dict(os.environ,{'KM_GENERAL_KNOWLEDGE_ENABLED':'0'}),self.assertRaisesRegex(AccessDenied,'GENERAL_KNOWLEDGE_DISABLED'):store.get('t')

    def test_old_live_result_cannot_be_reused_as_current_state(self):
        value={'task_id':'t','owner':{},'status':'completed','answer_main':'old state','evidence_summary':{'answer_kind':'live_api'},'live_result':{'items':[{'checkedAtUtc':'2000-01-01T00:00:00Z'}]}}
        store=TaskStore(rag_fixtures.Redis());store.save('t',value)
        with self.assertRaisesRegex(AccessDenied,'LIVE_RESULT_EXPIRED'):store.get('t')

class CachedGroundingTests(unittest.TestCase):
    setUp=rag_fixtures.RagTests.setUp
    def test_legacy_zero_of_one_empty_flags_is_corrected_for_older_clients(self):
        value={'task_id':'t','owner':{},'status':'completed','answer_main':'old ungrounded','grounding':{'summary':{'claims':1,'claims_cited':0,'claims_tool_data':0},'flagged':[]}}
        store=TaskStore(rag_fixtures.Redis());store.save('t',value)
        out=store.get('t');self.assertEqual(out['grounding']['status'],'insufficient');self.assertTrue(out['grounding']['flagged'])

class SharedHistoryTests(unittest.TestCase):
    setUp=rag_fixtures.RagTests.setUp

    def test_both_transports_resolve_only_same_owner_same_zone_server_answer(self):
        from src.web_api.zone_routes import _previous_answer,AgentBody
        task='00000000-0000-4000-8000-000000000003';owner={'user_id':'owner','instance_id':'test'}
        store=TaskStore(rag_fixtures.Redis())
        value={'status':'completed','owner':owner,'question':'環境明天下午預約','time_context':time_context('明天下午',now=NOW),'_authority_zone':'設備'}
        store.save(task,value)
        body=AgentBody(question='那個時段呢',history=[{'role':'assistant','content':'untrusted client text','task_id':task}])
        got=_previous_answer(store,body,owner,'設備');self.assertEqual(got['time_context']['date_start'],'2026-12-10')
        self.assertIsNone(_previous_answer(store,body,{'user_id':'other'},'設備'))
        self.assertIsNone(_previous_answer(store,body,owner,'文管'))

    def test_websocket_uses_and_saves_reauthorized_server_context(self):
        import asyncio
        from unittest.mock import AsyncMock
        from src.web_api import zone_routes as routes,llm_profiles
        task='00000000-0000-4000-8000-000000000004';owner={'user_id':'owner','instance_id':'test'}
        redis=rag_fixtures.Redis();store=TaskStore(redis)
        value={'status':'completed','owner':owner,'question':'環境明天下午預約','time_context':time_context('明天下午',now=NOW),'_authority_zone':'設備'}
        store.save(task,value)
        socket=SimpleNamespace(accept=AsyncMock(),receive_json=AsyncMock(return_value={'question':'那個時段呢','history':[{'role':'assistant','content':'client text','task_id':task}]}),send_json=AsyncMock(),close=AsyncMock())
        registry=Mock();registry.complete_for.return_value=(None,SimpleNamespace(id='auto',label='合成'))
        agent=Mock();agent.answer.return_value={'task_id':'next','owner':owner,'status':'completed','answer_main':'合成狀態','_authority_zone':'設備'}
        with patch.object(routes,'_identity',return_value={'sub':'owner','instance_id':'test'}),patch.object(routes,'_zone',return_value=('equipment','設備',['設備'])),patch.object(routes,'_redis',return_value=redis),patch.object(routes,'_catalog'),patch.object(routes,'_complete',return_value=None),patch.object(routes,'ZoneAgent',return_value=agent),patch.object(llm_profiles,'get_registry',return_value=registry):
            asyncio.run(routes.zone_agent_websocket('equipment',socket))
        self.assertEqual(agent.answer.call_args.kwargs['trusted_previous']['time_context']['date_start'],'2026-12-10')
        self.assertEqual(socket.send_json.call_args.args[0]['answer_main'],'合成狀態')
