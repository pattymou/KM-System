"""Generic conversation contracts using existing authorized RAG fixtures, never live acceptance."""
import unittest
from src.zone_pages.agent import ZoneAgent,TaskStore
import test_phase4_rag as fixtures


class DialogueTests(unittest.TestCase):
    setUp = fixtures.RagTests.setUp

    def ask(self, question, previous=None):
        value=ZoneAgent(self.catalog, self.model).answer(
            task_id='next', zone_label='設備', zone_names=['設備'], question=question,
            history=[], owner={'user_id':'u'}, file_records={}, emit=lambda _:None,
            trusted_previous=previous)
        store=TaskStore(fixtures.Redis());store.save('next',value)
        return store.get('next',owner={'user_id':'u'})

    def test_extension_and_manual_question_use_the_same_retrieval_context(self):
        first=self.ask('MODEL-A 的操作流程')
        first['extension']['followups']=['請整理測試限制與風險']
        second=self.ask('請整理測試限制與風險',first)
        self.assertTrue(second['evidence_summary']['previous_result_reused'])
        self.assertIn('MODEL-A',self.search.call_args.args[0])

    def test_third_turn_preserves_resolved_subject(self):
        first=self.ask('MODEL-A 的操作流程')
        second=self.ask('那限制呢',first)
        self.ask('那如何驗證',second)
        self.assertIn('MODEL-A',self.search.call_args.args[0])

    def test_new_explicit_identifier_drops_previous_passages(self):
        first=self.ask('MODEL-A100 操作流程')
        self.search.return_value=[]
        self.model.reset_mock()
        result=self.ask('那 MODEL-B200 的操作流程呢',first)
        self.assertFalse(result['evidence_summary']['previous_result_reused'])
        self.assertEqual(result['citations'],[])
        self.model.assert_not_called()

    def test_ellipsis_without_prefix_resolves_previous_subject(self):
        first=self.ask('MODEL-A 的操作流程')
        result=self.ask('測試限制呢？',first)
        self.assertTrue(result['evidence_summary']['previous_result_reused'])

    def test_followups_do_not_repeat_current_or_previous_questions(self):
        self.model.return_value='Power: 23 dBm。[S1]\n追問：說明設備｜說明設備？｜請整理測試限制'
        result=self.ask('說明設備')
        self.assertEqual(result['extension']['followups'],['請整理測試限制'])

    def test_holdout_identifiers_and_wording_share_the_same_contract(self):
        from src.zone_pages.agent import continues_question
        for name in ['ORION-47','ADC_902','SCOPE-X73']:
            prior={'question':name+' 的校準條件','extension':{'followups':['請說明誤差預算']}}
            for question in ['量測不確定度呢？','then explain uncertainty','請說明誤差預算']:
                with self.subTest(name=name,question=question):self.assertTrue(continues_question(question,prior))
            self.assertFalse(continues_question('那 UNKNOWN-682 的校準條件呢',prior))
            self.assertFalse(continues_question('改談光纖接頭清潔流程',prior))

    def test_repeated_passage_has_one_citation_number(self):
        first=self.ask('MODEL-A 的操作流程')
        second=self.ask('那限制呢',first)
        self.assertEqual(len(second['_authority_passages']),1)

    def test_revoked_previous_result_never_enters_followup_model(self):
        from src.csit_access import policy_hash
        from src.knowledge_access import AccessDenied
        first=self.ask('MODEL-A 的操作流程')
        p=self.policies[self.ref.document_id,1,'VendorFile'];p['isRevoked']=True;p['policyHash']=policy_hash(p)
        self.model.reset_mock()
        with self.assertRaises(AccessDenied):self.ask('那限制呢',first)
        self.model.assert_not_called()

    def test_followup_after_switch_excludes_older_product_thread(self):
        from src.zone_pages.conversation import history_context
        from src.web_api.zone_routes import AgentBody,Turn
        import uuid
        cid=str(uuid.uuid4());store=TaskStore(fixtures.Redis())
        ids=[]
        for name in ['ORION-47','ADC-902']:
            value=self.ask(name+' 操作流程')
            value.update(conversation_id=cid,question=name+' 操作流程',_retrieval_question=name+' 操作流程')
            task=str(uuid.uuid4());store.save(task,value);ids.append(task)
        body=AgentBody(question='那限制呢',conversation_id=cid,history=[Turn(role='assistant',task_id=t,content='') for t in ids])
        context=history_context(store,body,{'user_id':'u'},'設備')
        self.assertEqual([v['question'] for v in context],['ADC-902 操作流程'])
