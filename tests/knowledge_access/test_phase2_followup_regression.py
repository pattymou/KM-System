"""Shared continuation and citation-repair regressions; synthetic, never live acceptance."""
import unittest
from src.zone_pages.agent import ZoneAgent,TaskStore
from src.web_api.openai_compatible_client import RagBudget
import test_phase4_rag as fixtures
import test_citation_binding as binding


class ContinuationQueries(unittest.TestCase):
    setUp=fixtures.RagTests.setUp

    def test_each_subquery_keeps_reauthorized_subject_context(self):
        self.doc['title']='OrionScope 操作手冊'
        self.hit['chunk']['content']='OrionScope Power: 23 dBm'
        agent=ZoneAgent(self.catalog,self.model)
        def ask(q,previous=None):
            value=agent.answer(task_id='t',zone_label='設備',zone_names=['設備'],question=q,history=[],owner={'user_id':'u'},file_records={},emit=lambda _:None,trusted_previous=previous)
            store=TaskStore(fixtures.Redis());store.save('t',value);return store.get('t')
        prior=ask('OrionScope 的操作流程與測試參數')
        self.search.reset_mock()
        result=ask('那限制呢？另外哪些條件應保持相同？',prior)
        self.assertGreater(len(self.search.call_args_list),1)
        for call in self.search.call_args_list:self.assertIn('OrionScope',call.args[0])
        self.assertLessEqual(len(result['query_plan']['queries']),3)
        self.assertTrue(all(len(q)<=2000 for q in result['query_plan']['queries']))


class RepairCoherence(unittest.TestCase):
    setUp=fixtures.RagTests.setUp
    run_answer=binding.RepairBinding.run_answer

    def test_pruned_premise_cannot_leave_an_orphaned_conclusion(self):
        first='未提供依據的因果前提。\n\n上述推論仍需驗證。[S1]'
        result=self.run_answer([first,'Bias: 1.8 V。[S1]文件缺少對照量測，無法確認原因。[S1]'])
        self.assertEqual(len(self.calls),2)
        self.assertEqual(result['citation_repair']['status'],'corrected')
        self.assertNotIn('上述推論',result['answer_main'])

    def test_budget_exhaustion_preserves_warning_instead_of_orphan_success(self):
        budget=RagBudget();budget.reserve([],512,0)
        first='An unverified premise.\n\nTherefore this inference needs verification.[S1]'
        result=self.run_answer([first],budget=budget)
        self.assertEqual(result['answer_main'],first)
        self.assertEqual(result['grounding']['status'],'insufficient')
        self.assertEqual(len(self.calls),1)
