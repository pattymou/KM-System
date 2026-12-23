"""Shared continuation and citation-repair regressions; synthetic, never live acceptance."""
import unittest
from unittest.mock import Mock
from src.zone_pages.agent import ZoneAgent,TaskStore,continues_question,grounding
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

    def test_format_request_is_a_continuation_without_a_named_format_map(self):
        prior={'question':'OrionScope 操作流程','extension':{'followups':[]}}
        for question in ['是否需要整理成實際設定檢查表？','是否要我再整理成可直接填寫的欄位格式？','請轉成可以填寫的表格','Please convert this into a checklist']:
            with self.subTest(question=question):self.assertTrue(continues_question(question,prior))
        self.assertFalse(continues_question('改談別的主題',prior))
        self.assertFalse(continues_question('請整理 NEW-482 的欄位格式',prior))
        self.assertFalse(continues_question('請轉成表格',None))

    def test_explicit_document_evidence_does_not_spend_a_classification_call(self):
        from src.zone_pages.planning import query_plan
        complete=Mock(side_effect=AssertionError('unnecessary classifier'))
        for q in ['請區分文件依據與仍待量測的推論。','Please distinguish document evidence from inference.',
                  '請把 OrionScope 文件事實和待驗證推論分開。',
                  'Separate document facts from hypotheses for OrionScope.']:
            self.assertIn('qdrant',query_plan(q,complete=complete)['tools'])
        complete.assert_not_called()

    def test_current_english_question_wins_over_resolved_chinese_context(self):
        agent=ZoneAgent(None,None)
        for current,english in [('What limitations still apply?',True),
                                ('Please distinguish document facts from inference.',True),
                                ('請用文件說明 What-if 條件。',False),('OrionScope',False)]:
            with self.subTest(current=current):
                messages=agent._messages('設備','OrionScope 操作流程\n接續問題：'+current,[],[],response_question=current)
                self.assertEqual('Response language: English' in messages[0]['content'],english)


class TemplateCells(unittest.TestCase):
    def test_empty_form_slots_are_not_document_facts(self):
        answer='| 欄位 | 紀錄 | 確認 |\n|---|---|---|\n| Bias | 待填 | □ |\n| Bias | 1.8 V [S1] | ☐ |'
        value=grounding(answer,'Bias: 1.8 V',1,1,{'S1':'Bias: 1.8 V'})
        self.assertEqual(value['status'],'source_referenced')
        self.assertEqual(value['summary']['claims'],1)

    def test_actual_values_and_claims_still_require_their_own_reference(self):
        for cell in ['TCP','1.8 V','待填 99 V','☑']:
            with self.subTest(cell=cell):
                self.assertEqual(grounding('| Bias | '+cell+' |','',1,1,{'S1':'Bias: 1.8 V'})['status'],'insufficient')


class RepairCoherence(unittest.TestCase):
    setUp=fixtures.RagTests.setUp
    run_answer=binding.RepairBinding.run_answer

    def test_citation_repair_cannot_replace_a_form_with_a_summary(self):
        self.hit['chunk']['content']='Mode: TCP'
        first='| 欄位 | 設定 | 紀錄 |\n|---|---|---|\n| 模式 | TCP | — |'
        result=self.run_answer([first,'模式 TCP。[S1]'])
        self.assertEqual(len(self.calls),2)
        self.assertNotIn('TCP',result['answer_main'])  # No unverified form or replacement summary.
        self.assertEqual(result['citation_repair']['status'],'rejected')
        self.assertEqual(result['grounding']['status'],'insufficient')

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
        self.assertNotIn('unverified premise',result['answer_main'])
        self.assertNotIn('Therefore',result['answer_main'])
        self.assertEqual(result['grounding']['status'],'insufficient')
        self.assertEqual(len(self.calls),1)
