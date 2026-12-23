"""Zone purpose, per-turn depth and isolation; synthetic local contracts only."""
import json,unittest,uuid
from dataclasses import replace
from unittest.mock import Mock
from types import SimpleNamespace
from src.zone_pages.agent import ZoneAgent,TaskStore,continues_question
from src.zone_pages.planning import response_strategy
from src.keeper.routing import requires_product_report,product_evidence_intent
from src.km_permissions import Permissions
from src.knowledge_access import knowledge_scope,AccessDenied
from src.csit_access import ResourceRef
from test_authority import fixture_context,subject,policy
import test_phase4_rag as fixtures


class StrategyTests(unittest.TestCase):
    def test_depth_is_selected_from_current_intent(self):
        cases={'這樣就通過嗎？':'confirmation','請列出量測數值':'values','比較兩種方法差異':'comparison',
               '分析異常原因並給改善建議':'analysis','還缺哪些資料？':'limitations','請轉成待填表格':'format',
               '那如何處理呢？':'followup'}
        for q,mode in cases.items():
            with self.subTest(q=q):self.assertEqual(response_strategy(q)['mode'],mode)
        for q in ['請詳細說明限制','比較數據，不要展開公式','Compare without detailed formulas']:
            self.assertFalse(response_strategy(q)['formula_detail'],q)
        self.assertEqual(response_strategy('只列缺口，不要比較表')['mode'],'limitations')
        self.assertEqual(response_strategy('所以這代表已完成實測嗎？')['mode'],'confirmation')
        self.assertTrue(response_strategy('請展開計算公式')['formula_detail'])

    def test_product_evidence_is_not_a_teaching_example(self):
        for q in ['確認 ORION-X17 能否正式驗收','用模擬數據確認 ORION-X17 能否正式驗收']:
            self.assertTrue(requires_product_report(q),q)
        for q in ['請解讀指南中的模擬驗收範例','比較兩種測試方法','ORION-X17 Throughput 測試方法是什麼','From document evidence, explain a simulated example']:
            self.assertFalse(requires_product_report(q),q)
        self.assertFalse(requires_product_report('不要用模擬資料判斷 ORION-X17 的驗收結果'))
        self.assertEqual(product_evidence_intent('請比較 ORION-X17 與 NOVA-Y29 的 DL 數值及驗收結果'),'comparison')
        self.assertEqual(product_evidence_intent('請提供產品測試報告'),'data')


class PolicyRagTests(unittest.TestCase):
    setUp=fixtures.RagTests.setUp

    def ask(self,q,zone='WiFi 知識專區',**kw):
        return ZoneAgent(self.catalog,self.model,**kw).answer(task_id=str(uuid.uuid4()),zone_label=zone,zone_names=[zone],
            question=q,history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None)

    def test_product_acceptance_in_technical_zone_guides_before_search_or_model(self):
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'user'))):
            r=self.ask('比較 ORION-X17 與 NOVA-Y29 的 DL 數值並依驗收門檻判斷結果')
        self.search.assert_not_called();self.model.assert_not_called()
        self.assertEqual(r['stop_reason'],'zone_guidance');self.assertEqual(r['navigation']['zone_ids'],['csit'])
        self.assertNotIn('/zones/',r['answer_main'])

    def test_technical_guide_cannot_be_product_report(self):
        self.hit['chunk']['content']='ORION-X17 所有數據均為模擬，DL 42 Mbps。'
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'user'))):
            r=self.ask('確認 ORION-X17 的 DL 是否可正式驗收',zone='產品驗證專區')
        self.model.assert_not_called();self.assertEqual(r['stop_reason'],'formal_evidence_missing_partial_data')
        self.assertTrue(r['citations']);self.assertIn('技術指南不是產品原始報告',r['answer_main'])

    def test_original_report_cross_zone_still_requires_source_authorization(self):
        ref=ResourceRef(str(uuid.uuid4()),1,'TestReport',str(uuid.uuid4()));who=subject(roles='CsitStaff')
        policies={(ref.document_id,1,'TestReport'):policy(ref)}
        ctx,client=fixture_context(who,policies);self.addCleanup(client.close);ctx.register('original','v1',ref)
        doc={'_source_key':'original','revision_id':'v1','source_type':'TestReport','title':'原始報告','publisher':'CSIT','analysis_eligible':True}
        hit={'doc':doc,'chunk':{'content':'ORION-X17 DL 42 Mbps，門檻 40 Mbps。','location_label':'第1頁'},'score':1}
        self.search.return_value=[hit];self.model.return_value='DL 42 Mbps。[S1]'
        with knowledge_scope(replace(ctx,permissions=Permissions(False,'user'))):
            r=self.ask('跨專區查詢 ORION-X17 的 DL 驗收結果')
        self.assertEqual(r['answer_main'],'DL 42 Mbps。[S1]');self.assertTrue(r['citations'])
        self.assertIn('產品驗證專區',self.search.call_args.args[1])
        self.model.reset_mock();hit['chunk']['content']='ORION-X17 SYNTHETIC_TEST：simulated data，DL 42 Mbps。'
        with knowledge_scope(replace(ctx,permissions=Permissions(False,'user'))):
            r=self.ask('確認 ORION-X17 是否可正式放行',zone='產品驗證專區')
        self.model.assert_not_called();self.assertEqual(r['stop_reason'],'formal_evidence_missing_partial_data')

    def test_cross_zone_does_not_expand_denied_zone(self):
        class Limited(Permissions):
            def zone(self,value,**kw):
                if value=='mobile':raise AccessDenied('KM_ZONE_ACCESS_DENIED')
                return super().zone(value,**kw)
        with knowledge_scope(replace(self.context,permissions=Limited(False,'user'))):
            self.ask('跨專區比較 WiFi MLO 與 5G NR 的概念')
        from src.csit_integration_v1.zones import search_names
        self.assertFalse(set(search_names('mobile')) & set(self.search.call_args.args[1]))

    def test_english_existing_attachment_with_simulated_stays_in_equipment_zone(self):
        self.doc['title']='SyntheticScope / DEV simulation'
        self.hit['chunk']['content']='Connection: port 1 -> DUT. Caution: calibrate before sweep. Simulated measurements: 10, 11.'
        self.model.return_value='Calibrate before sweep [S1]. Simulated numbers cannot establish a pass/fail verdict [S1].'
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'user'))):
            r=self.ask('From the existing SyntheticScope attachment, which connection precautions are documented, and can its simulated numbers establish a verdict?',zone='設備儀器專區')
            self.assertNotEqual(r['stop_reason'],'zone_guidance')
            self.assertTrue(r['citations']);self.model.assert_called_once()
            self.model.reset_mock()
            r2=self.ask('From the existing SyntheticScope attachment, can its simulated values support a verdict?',zone='設備儀器專區')
            self.assertNotEqual(r2['stop_reason'],'zone_guidance')
            self.assertTrue(r2['citations']);self.model.assert_called_once()
            self.model.reset_mock();self.search.reset_mock()
            guide=self.ask('From the technical guide, explain a 5G NR simulated example',zone='設備儀器專區')
            self.assertEqual(guide['stop_reason'],'zone_guidance')
            self.assertEqual(guide['navigation']['zone_ids'],['mobile'])
            self.search.assert_not_called();self.model.assert_not_called()

    def test_cross_zone_negated_formal_acceptance_stays_authorized_cross_zone_synthesis(self):
        self.doc['title']='SyntheticGuide 與 SyntheticMeter'
        self.hit['chunk']['content']='5G NR guide and SyntheticMeter simulation setup.'
        self.model.return_value='兩份文件列出用途與模擬條件。[S1]'
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'user'))):
            r=self.ask('請跨專區整合《5G NR 技術指南》與《SyntheticMeter 模擬文件》，說明用途與缺口，不把模擬資料當成正式驗收。',zone='設備儀器專區')
        self.assertFalse(r['query_plan']['requires_product_report'])
        self.assertEqual(r['query_plan']['zone_scope'],'authorized_cross_zone')
        self.assertNotEqual(r['stop_reason'],'formal_evidence_missing_partial_data')
        self.assertIn('行動通訊知識專區',self.search.call_args.args[1])
        self.assertIn('設備儀器專區',self.search.call_args.args[1])
        self.model.assert_called_once()

    def test_followup_keeps_subject_but_not_parent_analysis_mode(self):
        stats=Mock();stats.consult.return_value=None
        first=self.ask('用模擬數據比較 OrionScope 與 NovaTool',zone='設備',stats=stats)
        store=TaskStore(fixtures.Redis());store.save(first['task_id'],first);first=store.get(first['task_id'])
        self.model.reset_mock();self.search.reset_mock();stats.reset_mock()
        q='這樣就通過嗎？'
        r=ZoneAgent(self.catalog,self.model,stats=stats).answer(task_id='next',zone_label='設備',zone_names=['設備'],question=q,
            history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None,with_stats=True,trusted_previous=first)
        self.assertTrue(r['evidence_summary']['previous_result_reused']);stats.consult.assert_not_called()
        self.assertIn('OrionScope',self.search.call_args.args[0]);self.assertFalse(r['query_plan']['numeric'])
        self.assertEqual(r['query_plan']['response_strategy']['mode'],'confirmation')
        self.assertEqual(self.model.call_args.args[0][-1]['content'].split('本輪問題：')[-1],q)
        self.assertNotIn('本題為產品工程數據比較',self.model.call_args.args[0][0]['content'])
        for followup in ['只列目前還缺哪些資料，不要比較表。','請說明還需要補什麼','僅列出缺哪些證據']:
            self.assertTrue(continues_question(followup,first),followup)
        self.assertFalse(continues_question('請列出另一種工具的公開規格',first))

    def test_independent_question_drops_all_old_context(self):
        self.doc['title']='LEGACY-X17 資料';self.hit['chunk']['content']='LEGACY-X17 Power 23 dBm。'
        first=self.ask('LEGACY-X17 操作流程',zone='設備');first.update(_context_question=first['question'],_context_answer=first['answer_main'])
        self.doc['title']='新主題';self.hit['chunk']['content']='新的測試方法，Power 23 dBm。';self.model.reset_mock()
        r=ZoneAgent(self.catalog,self.model).answer(task_id='new',zone_label='設備',zone_names=['設備'],question='請說明新的測試方法',
            history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None,trusted_previous=first,trusted_history=[first])
        self.assertFalse(r['evidence_summary']['previous_result_reused']);self.assertNotIn('LEGACY-X17',str(self.model.call_args))
        self.assertFalse(continues_question('那比較 NEW-X18 與 OTHER-Y19 呢？',first))

    def test_history_chain_stops_at_independent_question(self):
        from src.zone_pages.conversation import history_context
        from src.web_api.zone_routes import AgentBody,Turn
        cid=str(uuid.uuid4());store=TaskStore(fixtures.Redis());ids=[]
        for q in ['AlphaScope 操作流程','BetaScope 操作流程']:
            r=self.ask(q,zone='設備');r['conversation_id']=cid;store.save(r['task_id'],r);ids.append(r['task_id'])
        body=AgentBody(question='只列目前還缺哪些資料，不要比較表。',conversation_id=cid,history=[Turn(role='assistant',task_id=t,content='') for t in ids])
        values=history_context(store,body,{'user_id':'u'},'設備')
        self.assertEqual(len(values),1);self.assertEqual(values[0]['question'],'BetaScope 操作流程')
        body=body.model_copy(update={'question':'請說明 AlphaScope 的獨立新問題'})
        self.assertEqual(history_context(store,body,{'user_id':'u'},'設備'),[])

    def test_prompt_budget_keeps_recent_context_without_duplicate_policy(self):
        r=self.ask('OrionScope 操作流程',zone='設備')
        store=TaskStore(fixtures.Redis());store.save(r['task_id'],r);r=store.get(r['task_id'])
        history=[{**r,'_context_question':'條件'*250,'_context_answer':str(i)+'參考'*700} for i in range(4)]
        messages=ZoneAgent(None,None)._messages('設備','那限制呢？',history,[])
        self.assertLessEqual(len(json.dumps(messages,ensure_ascii=False).encode()),30000)
        self.assertGreater(len(messages),2)
        self.assertEqual(messages[0]['content'].count('本輪回答策略（優先於前輪結構）'),1)
