"""Current-document follow-ups and explicit navigation, with source fences intact."""
from dataclasses import replace
import unittest
from unittest.mock import Mock

from src.knowledge_access import knowledge_scope, AccessDenied
from src.km_permissions import Permissions
from src.zone_pages.agent import ZoneAgent, TaskStore
from src.csit_access import policy_hash
import test_phase4_rag as fixtures


class DocumentFollowupRouting(unittest.TestCase):
    setUp=fixtures.RagTests.setUp

    def ask(self, question, previous=None):
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'user'))):
            value=ZoneAgent(self.catalog,self.model).answer(task_id='test',zone_label='設備儀器專區',
                zone_names=['設備儀器專區'],question=question,history=[],owner={'user_id':'u'},
                file_records={},emit=lambda _:None,trusted_previous=previous)
            store=TaskStore(fixtures.Redis());store.save('test',value)
            return store.get('test',owner={'user_id':'u'})

    def first(self, suggestion='請整理該文件的模擬量測結果並說明其限制'):
        self.model.return_value='Power: 23 dBm。[S1]\n追問：'+suggestion
        return self.ask('請依設備文件說明用途與注意事項')

    def test_server_suggestion_keeps_zone_even_when_words_match_other_capabilities(self):
        for word in ['量測','測量']:
            q='請整理該文件的模擬'+word+'結果並說明其限制'
            first=self.first(q);self.model.reset_mock();self.search.reset_mock()
            self.model.return_value='文件的模擬結果為 Power: 23 dBm。[S1]'
            result=self.ask(q,first)
            self.assertNotEqual(result['stop_reason'],'zone_guidance')
            self.assertTrue(result['evidence_summary']['previous_result_reused'])
            self.assertTrue(result['citations']);self.model.assert_called_once()
            self.assertEqual(self.search.call_args.args[1],['設備儀器專區'])

    def test_manual_reference_and_missing_data_stay_in_current_document(self):
        first=self.first();self.model.return_value='文件僅列功率，無法確認其他量測結果。[S1]'
        result=self.ask('請說明同一份文件尚缺哪些量測資料',first)
        self.assertNotEqual(result['stop_reason'],'zone_guidance')
        self.assertTrue(result['evidence_summary']['previous_result_reused'])
        self.assertIn('無法確認',result['answer_main'])

    def test_explicit_new_topic_guides_without_old_document_or_raw_url(self):
        first=self.first();self.search.reset_mock();self.model.reset_mock()
        result=self.ask('換個主題，請說明 PON 與 DOCSIS 的原理',first)
        self.assertEqual(result['stop_reason'],'zone_guidance')
        self.assertEqual(result['navigation']['zone_ids'],['broadband'])
        self.assertNotIn('%',result['answer_main']);self.assertNotIn('/zones/',result['answer_main'])
        self.search.assert_not_called();self.model.assert_not_called()

    def test_revoked_document_cannot_be_used_for_a_followup(self):
        first=self.first();value=self.policies[self.ref.document_id,1,'VendorFile']
        value['isRevoked']=True;value['policyHash']=policy_hash(value);self.model.reset_mock()
        with self.assertRaises(AccessDenied):self.ask('請整理該文件的模擬結果',first)
        self.model.assert_not_called()

    def test_unauthorized_request_is_denied_before_any_zone_offer(self):
        self.model.reset_mock();self.search.reset_mock()
        result=self.ask('請提供其他部門的測試報告與數值')
        self.assertEqual(result['stop_reason'],'denied')
        self.assertEqual(result['citations'],[])
        self.assertNotIn('navigation',result);self.model.assert_not_called()

    def test_merging_same_document_sections_is_not_cross_zone_navigation(self):
        first=self.first();result=self.ask('請整合該文件的模擬量測結果與限制',first)
        self.assertNotEqual(result['stop_reason'],'zone_guidance')
        self.assertEqual(result['query_plan']['zone_scope'],'current_document')

    def test_explicit_comparison_can_search_other_authorized_documents_in_zone(self):
        question='那請比較其他設備文件的接線差異'
        first=self.first(question);documents=Mock(return_value=[]);self.catalog.documents=documents
        result=self.ask(question,first)
        documents.assert_not_called()
        self.assertTrue(result['evidence_summary']['previous_result_reused'])
        self.assertNotEqual(result['stop_reason'],'zone_guidance')

    def test_document_values_do_not_enter_unrelated_report_statistics(self):
        first=self.first();stats=Mock();self.model.return_value='Power: 23 dBm。[S1]'
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'user'))):
            result=ZoneAgent(self.catalog,self.model,stats=stats).answer(task_id='test',zone_label='設備儀器專區',
                zone_names=['設備儀器專區'],question='請列出該文件的模擬數據與限制',history=[],owner={'user_id':'u'},
                file_records={},emit=lambda _:None,trusted_previous=first,with_stats=True)
        stats.consult.assert_not_called();self.assertTrue(result['citations'])


if __name__=='__main__':unittest.main()
