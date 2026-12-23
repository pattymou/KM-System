"""Authorized attachment data is distinct from formal acceptance evidence."""
import json,unittest,uuid
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from src.keeper import routing
from src.zone_pages import planning
from src.zone_pages.agent import ZoneAgent,grounding,TaskStore,citation_check
from src.knowledge_access import knowledge_scope,AccessDenied
from src.csit_access import ResourceRef
from src.km_permissions import Permissions
from test_authority import fixture_context,subject,policy
import test_phase4_rag as fixtures


class ProductIntentTests(unittest.TestCase):
    def test_four_purposes_and_explicit_simulation(self):
        cases={'ORION-X17 的 DL 數值':'data','比較 ORION-X17 與 NOVA-Y29 的測試結果':'comparison',
               '比較 ORION-X17 與 NOVA-Y29，依 45 Mbps 的 DL 驗收門檻判斷':'threshold',
               '確認 ORION-X17 是否可正式驗收及放行':'formal_release',
               '比較 ORION-X17 與 NOVA-Y29 的模擬 DL 數據':'comparison',
               '比較 ORION-X17 數值，不做正式放行':'comparison',
               '比較 ORION-X17 數值，不推定正式驗收':'comparison',
               '比較 ORION-X17 數值，不涉及正式產品放行':'comparison',
               '比較 ORION-X17 數值，不作正式驗收或放行':'comparison',
               '比較 ORION-X17 數值，不作正式驗收，但請確認是否可放行':'formal_release',
               '整理兩份文件用途與條件，不把模擬資料當成正式驗收':'none',
               '比較 ORION-X17 與 NOVA-Y29 的模擬結果，不得將模擬數據視為正式產品驗收':'comparison',
               'Compare ORION-X17 values without treating simulated data as formal acceptance':'comparison',
               'Do not use simulated numbers as release approval, but confirm whether production release is approved':'formal_release',
               '請說明正式驗收的概念':'none'}
        for q,intent in cases.items():
            with self.subTest(q=q):self.assertEqual(routing.product_evidence_intent(q),intent)
        self.assertEqual(routing.product_evidence_intent('Compare Alpha and Beta DL values',product_context=True),'comparison')
        route=routing.route('Compare Alpha and Beta DL values',None,product_context=True,allowed_zone_ids=['csit','wifi'])
        self.assertEqual([z['id'] for z in route['zones']],['csit'])

    def test_only_threshold_operands_enter_declared_input_evidence(self):
        values=planning.threshold_conditions('ORION-X17 DL 99 Mbps，請依 45 Mbps 的 DL 門檻判斷。')
        self.assertEqual(len(values),1);self.assertIn('45 Mbps',values[0]);self.assertNotIn('99',values[0])
        self.assertEqual(planning.threshold_conditions('不要使用 45 Mbps 的門檻'),[])
        self.assertEqual(planning.threshold_conditions('產品數據 99 Mbps'),[])

    def test_declared_threshold_cannot_be_promoted_to_measured_result(self):
        passages=[{'content':'DL 42 Mbps。'},{'content':'假設 DL 門檻 45 Mbps。','evidence_kind':'user_condition'}]
        self.assertEqual(citation_check('實測 DL 45 Mbps。[S2]',passages)['status'],'insufficient')
        self.assertEqual(citation_check('本輪假設 DL 門檻 45 Mbps。[S2]',passages)['status'],'source_referenced')
        bad='| 實測 DL |\n|---|\n|45 Mbps [S2]|'
        good=bad.replace('實測 DL','本輪假設 DL 門檻')
        self.assertEqual(citation_check(bad,passages)['status'],'insufficient')
        self.assertEqual(citation_check(good,passages)['status'],'source_referenced')
        bad='| 產品 | 本輪假設門檻判定 |\n|---|---|\n|ORION-X17|45 Mbps；未達本輪假設條件 [S2]|'
        self.assertEqual(citation_check(bad,passages)['status'],'insufficient')
        self.assertEqual(citation_check(bad.replace('[S2]','[S1][S2]'),passages)['status'],'source_referenced')
        self.assertEqual(citation_check('未達本輪假設條件。[S2]',passages)['status'],'insufficient')


class ProductAttachmentTests(unittest.TestCase):
    setUp=fixtures.RagTests.setUp

    def attachment_scope(self, *, denied=False):
        self.attachment=ResourceRef(str(uuid.uuid4()),1,'VerificationApplicationAttachment',str(uuid.uuid4()))
        who=subject(roles='CsitStaff')
        pol=policy(self.attachment,owningDepartment='RD-B' if denied else who.department)
        ctx,client=fixture_context(who,{(self.attachment.document_id,1,self.attachment.source_type):pol})
        self.addCleanup(client.close);ctx.register('attachment','v1',self.attachment)
        self.doc={'_source_key':'attachment','revision_id':'v1','title':'ORION-X17 附件','publisher':'驗證申請附件','analysis_eligible':True}
        self.hit={'doc':self.doc,'chunk':{'content':'ORION-X17 模擬 DL 42 Mbps，UL 尚未量測。','location_label':'第1頁'},'score':1}
        self.search.return_value=[self.hit]
        return replace(ctx,permissions=Permissions(False,'user'))

    def ask(self,q,**kw):
        return ZoneAgent(self.catalog,self.model,**kw).answer(task_id=str(uuid.uuid4()),zone_label='產品驗證專區',
            zone_names=['產品驗證專區'],question=q,history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None)

    def test_authorized_attachment_without_report_label_can_answer_comparison(self):
        with knowledge_scope(self.attachment_scope()):
            self.model.return_value='ORION-X17 模擬 DL 42 Mbps；UL 尚未量測。[S1]'
            r=self.ask('比較 ORION-X17 與 NOVA-Y29 的 DL、UL 測試結果')
        self.model.assert_called_once();self.assertTrue(r['citations']);self.assertEqual(r['grounding']['flagged'],[])
        self.assertEqual(r['citations'][0]['source_reference']['source_type'],'VerificationApplicationAttachment')
        self.assertNotIn('original_product_report_required',r['stop_reason'])
        system=self.model.call_args.args[0][0]['content'];self.assertIn('先回答可確認部分',system)
        self.assertIn('來源型別：VerificationApplicationAttachment',self.model.call_args.args[0][-1]['content'])

    def test_user_threshold_is_separate_from_document_measurements(self):
        with knowledge_scope(self.attachment_scope()):
            self.model.return_value='ORION-X17 模擬 DL 42 Mbps。[S1]\n使用者指定的假設 DL 門檻為 45 Mbps，並非文件規格。[S2]'
            r=self.ask('查 ORION-X17 的 DL，依 45 Mbps 的 DL 門檻判斷')
        self.assertEqual(r['grounding']['flagged'],[])
        self.assertEqual(r['citations'][1]['evidence_kind'],'user_condition')
        self.assertIsNone(r['citations'][1]['source_reference'])
        self.assertFalse(r['citations'][1]['analysis_eligible'])
        texts={c['ref']:p['content'] for c,p in zip(r['citations'],r['_authority_passages'])}
        bad=grounding('ORION-X17 DL 99 Mbps。[S2]','',1,1,texts)
        self.assertTrue(any(f['kind']=='value_not_found' for f in bad['flagged']))

    def test_formal_release_cannot_be_decided_from_simulated_attachment(self):
        with knowledge_scope(self.attachment_scope()):
            r=self.ask('確認 ORION-X17 是否可正式放行')
        self.model.assert_not_called();self.assertEqual(r['stop_reason'],'formal_evidence_missing_partial_data')
        self.assertIn('不足以確認正式',r['answer_main']);self.assertIn('42 Mbps',r['answer_main']);self.assertTrue(r['citations'])

    def test_source_department_denial_still_prevents_generation(self):
        with knowledge_scope(self.attachment_scope(denied=True)):
            with self.assertRaisesRegex(AccessDenied,'DEPARTMENT'):
                self.ask('比較 ORION-X17 與 NOVA-Y29 的 DL 測試結果')
        self.model.assert_not_called()

    def test_compound_question_reserves_existing_authorized_fallback_within_budget(self):
        ref=ResourceRef(str(uuid.uuid4()),1,'DocumentLibraryFile',str(uuid.uuid4()))
        ctx,client=fixture_context(subject(roles='CsitStaff'),{(ref.document_id,1,ref.source_type):policy(ref)})
        self.addCleanup(client.close);ctx.register('guide','v1',ref)
        doc={'_source_key':'guide','revision_id':'v1','title':'ORION-X17 技術指南','publisher':'文件庫','analysis_eligible':True}
        hit={'doc':doc,'chunk':{'content':'ORION-X17 模擬 DL 42 Mbps。','location_label':'第1頁'},'score':1}
        self.search.side_effect=lambda q,zones,**kw:[] if '產品驗證專區' in zones else [hit]
        self.model.return_value='ORION-X17 模擬 DL 42 Mbps。[S1]'
        with knowledge_scope(replace(ctx,permissions=Permissions(False,'user'))):
            r=self.ask('比較 ORION-X17 與 NOVA-Y29 的 DL 測試結果；先列可確認部分，另一款不要補造。')
        self.assertEqual(self.search.call_count,3);self.model.assert_called_once();self.assertTrue(r['citations'])
        self.assertEqual(self.search.call_args.kwargs['filters'],{'source_type':'DocumentLibraryFile'})
        self.assertIn('WiFi 知識專區',self.search.call_args.args[1])

    def test_new_threshold_replaces_prior_condition_and_new_topic_drops_it(self):
        with knowledge_scope(self.attachment_scope()):
            self.model.return_value='模擬 DL 42 Mbps。[S1]'
            first=self.ask('ORION-X17 依 45 Mbps 的 DL 門檻判斷')
            store=TaskStore(fixtures.Redis());store.save(first['task_id'],first);first=store.get(first['task_id'])
            args=dict(zone_label='產品驗證專區',zone_names=['產品驗證專區'],history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None,trusted_previous=first)
            agent=ZoneAgent(self.catalog,self.model)
            r=agent.answer(task_id='new-limit',question='那依 43 Mbps 的 DL 門檻呢？',**args)
            conditions=[p['content'] for p in r['_authority_passages'] if p.get('evidence_kind')=='user_condition']
            self.assertEqual(len(conditions),1);self.assertIn('43 Mbps',conditions[0]);self.assertNotIn('45 Mbps',conditions[0])
            r=agent.answer(task_id='clear-limit',question='那取消之前的假設門檻，只列文件數據。',**args)
            self.assertNotIn('user_condition',[p.get('evidence_kind') for p in r.get('_authority_passages',[])])
            r=agent.answer(task_id='new-topic',question='新的 WiFi 測試方法是什麼？',**args)
            self.assertNotIn('user_condition',[p.get('evidence_kind') for p in r.get('_authority_passages',[])])

    def test_prior_runtime_cache_is_reclassified_without_losing_formal_followup_gate(self):
        with knowledge_scope(self.attachment_scope()):
            store=TaskStore(fixtures.Redis());self.model.return_value='ORION-X17 模擬 DL 42 Mbps。[S1]'
            for initial,formal in [('比較 ORION-X17 與 NOVA-Y29 的 DL 測試結果',False),('確認 ORION-X17 是否可正式放行',True)]:
                first=self.ask(initial);store.save(first['task_id'],first);first=store.get(first['task_id'])
                first['query_plan'].pop('product_evidence_intent');first['query_plan']['requires_product_report']=True
                self.model.reset_mock()
                r=ZoneAgent(self.catalog,self.model).answer(task_id=str(uuid.uuid4()),zone_label='產品驗證專區',zone_names=['產品驗證專區'],
                    question='所以這就能通過嗎？',history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None,trusted_previous=first)
                self.assertEqual(r['query_plan']['requires_product_report'],formal)
                if formal:self.model.assert_not_called()
                else:self.model.assert_called()


class PartialCatalogTests(unittest.TestCase):
    def test_denied_attachment_is_filtered_but_authorized_related_part_still_answers(self):
        from src.zone_pages.catalog import ZoneCatalog
        own=ResourceRef(str(uuid.uuid4()),1,'VerificationApplicationAttachment',str(uuid.uuid4()))
        foreign=ResourceRef(str(uuid.uuid4()),1,'VerificationApplicationAttachment',str(uuid.uuid4()))
        policies={(r.document_id,1,r.source_type):policy(r,owningDepartment=d) for r,d in [(own,'RD-A'),(foreign,'RD-B')]}
        ctx,client=fixture_context(subject(roles='CsitStaff'),policies);self.addCleanup(client.close)
        fetched=[]
        points={r.document_id:SimpleNamespace(id=r.document_id,score=1,payload={'document_id':r.document_id,'document_version':1,
            'source_type':r.source_type,'source_entity_id':r.source_entity_id,'topic_zone':'產品驗證專區','doc_name':name,'content':content})
            for r,name,content in [(own,'ORION-X17 附件','ORION-X17 模擬 DL 42 Mbps。'),(foreign,'NOVA-Y29 附件','FOREIGN_SENTINEL 99 Mbps。')]}
        class Qdrant:
            def scroll(self,collection,**kw):
                fields=kw['with_payload']
                if fields is True:
                    filters=json.dumps(kw['scroll_filter'].model_dump())
                    assert own.document_id in filters and foreign.document_id not in filters
                    return [points[own.document_id]],None
                assert isinstance(fields,list) and 'content' not in fields
                return [SimpleNamespace(id=p.id,payload={k:v for k,v in p.payload.items() if k in fields}) for p in points.values()],None
            def retrieve(self,collection,ids,**kw):
                fetched.extend(ids);return [points[i] for i in ids]
            def query_points(self,collection,**kw):
                filters=json.dumps(kw['query_filter'].model_dump())
                assert own.document_id in filters and foreign.document_id not in filters
                return SimpleNamespace(points=[points[own.document_id]])
        catalog=ZoneCatalog(Qdrant(),lambda _:[[1,0]],sources=[('fixture',None,'content',())])
        model=Mock(return_value='ORION-X17 模擬 DL 42 Mbps；另一產品的可比較數據尚未取得。[S1]')
        with knowledge_scope(replace(ctx,permissions=Permissions(False,'user'))):
            r=ZoneAgent(catalog,model).answer(task_id='partial',zone_label='產品驗證專區',zone_names=['產品驗證專區'],
                question='比較 ORION-X17 與 NOVA-Y29 的 DL 測試結果',history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None)
        self.assertEqual(fetched,[own.document_id]);model.assert_called_once()
        self.assertIn('42 Mbps',r['answer_main']);self.assertTrue(r['citations']);self.assertEqual(r['grounding']['flagged'],[])
        self.assertNotIn('FOREIGN_SENTINEL',str(model.call_args));self.assertNotIn('99 Mbps',str(r))
