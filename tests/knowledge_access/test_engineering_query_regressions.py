"""精確工程識別字與跨領域導引；只用合成文件及模擬模型。"""
import json
import unittest
from unittest.mock import Mock
from src.keeper import routing
from src.zone_pages.relevance import relevance
from test_phase4_rag import RagTests


class EngineeringRelevanceTests(unittest.TestCase):
    def test_unknown_model_cannot_match_generic_throughput_or_semantic_score(self):
        for query in ('ZZ-KM-9999 Throughput 測試報告', 'MODEL-X900 DL Throughput'):
            self.assertFalse(relevance(query, 'WiFi MLO DL Throughput 5800 Mbps', semantic_score=.99)['accepted'])

    def test_each_comparison_document_may_match_one_requested_identifier(self):
        query='比較 DEV-A100 與 DEV-B200 的 DL Throughput'
        for model in ('DEV-A100', 'DEV-B200'):
            self.assertTrue(relevance(query, 'DL Throughput 850 Mbps', title=model+' 報告')['accepted'])
        self.assertFalse(relevance(query, 'DL Throughput 5800 Mbps', title='DEV-C300 報告')['accepted'])

    def test_identifiers_are_case_insensitive_and_have_literal_boundaries(self):
        self.assertTrue(relevance('DEV-A100 Throughput', 'dev-a100 Throughput 850 Mbps')['accepted'])
        self.assertFalse(relevance('DEV-A100 Throughput', 'DEV-A1000 Throughput 850 Mbps')['accepted'])
        self.assertTrue(relevance('Wi-Fi MLO 原理', 'Wi-Fi Multi-Link Operation')['accepted'])


class EngineeringAgentTests(unittest.TestCase):
    setUp=RagTests.setUp
    answer=RagTests.answer

    def test_rewritten_query_cannot_bring_another_models_evidence_into_answer(self):
        self.doc['title']='WiFi MLO 測試報告'
        self.hit['chunk']['content']='WiFi MLO Throughput 5800 Mbps'
        planner=Mock(return_value=json.dumps({'category':'enterprise_knowledge','operation':'unknown','entity':'ZZ-KM-9999','query_rewrites':['WiFi MLO Throughput']}))
        self.model.return_value='WiFi MLO Throughput 5800 Mbps。[S1]'
        value=self.answer('ZZ-KM-9999 相關資訊',planner_complete=planner)
        self.assertGreater(self.search.call_count,1)
        self.model.assert_not_called()
        self.assertEqual(value['citations'],[])
        self.assertNotIn('5800',value['answer_main'])

    def test_requested_model_still_reaches_existing_answer_path(self):
        self.doc['title']='DEV-A100 產品報告'
        self.hit['chunk']['content']='DEV-A100 DL Throughput 850 Mbps'
        self.model.return_value='DL Throughput 850 Mbps。[S1]'
        value=self.answer('解讀 DEV-A100 指南的模擬 Throughput 範例')
        self.assertTrue(value['citations'])
        self.model.assert_called()


class CrossDomainGuideTests(unittest.TestCase):
    def test_domain_free_tools_offer_authorized_capability_choices(self):
        model=lambda m:json.dumps({'intent':'route','operation':'technical_knowledge','zones':[]})
        value=routing.route('Chariot 與 iPerf3 的差異',model,allowed_zone_ids=['wifi','mobile','broadband'])
        self.assertTrue(value['clarify'])
        self.assertEqual(value['zones'],[])
        self.assertEqual({z['id'] for z in value['all_zones']},{'wifi','mobile','broadband'})

    def test_choices_do_not_override_explicit_domain_or_permissions(self):
        value=routing.route('5G Chariot 與 iPerf3 的差異',None,allowed_zone_ids=['mobile','wifi'])
        self.assertEqual([z['id'] for z in value['zones']],['mobile'])
        value=routing.route('Alpha 與 Beta 的差異',None,allowed_zone_ids=['mobile'])
        self.assertEqual([z['id'] for z in value['all_zones']],['mobile'])
        self.assertTrue(value['clarify'])
        value=routing.route('Alpha 測試方法',None,allowed_zone_ids=['equipment'],external=True)
        self.assertFalse(value['all_zones'])
