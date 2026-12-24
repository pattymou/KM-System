"""Citation efficiency and safe partial answers; synthetic, no live services."""
import unittest
from unittest.mock import patch

from src.zone_pages.agent import citation_check
from src.web_api.openai_compatible_client import RagBudget, RagBudgetExceeded
from tests.knowledge_access import test_citation_binding as binding


class HeaderRoles(unittest.TestCase):
    def test_numeric_header_does_not_make_nominal_neighbours_claims(self):
        text='| Metric | Threshold 42 V [S1] |\n| --- | --- |\n| Bias | 1.8 V [S1] |'
        report=citation_check(text,[{'content':'Threshold 42 V; Bias 1.8 V'}])
        self.assertFalse(report['flagged'])

    def test_numeric_or_assertive_header_stays_strict(self):
        for header in ['Threshold 99 V [S1]','Bias is valid','Threshold 42 V']:
            with self.subTest(header=header):
                text='| Metric | '+header+' |\n| --- | --- |\n| Bias | 1.8 V [S1] |'
                self.assertTrue(citation_check(text,[{'content':'Bias 1.8 V; Threshold 42 V'}])['flagged'])

    def test_bold_nominal_labels_are_structural_but_facts_are_not(self):
        for label in ['追加驗證：','Further checks:','接線程序','工程改善建議']:
            self.assertFalse(citation_check('**'+label+'**\n\nBias 1.8 V。[S1]',[{'content':'Bias 1.8 V'}])['flagged'])
        for label in ['Bias 99 V','設備已通過','Bias is valid']:
            self.assertTrue(citation_check('**'+label+'**\n\nBias 1.8 V。[S1]',[{'content':'Bias 1.8 V'}])['flagged'])

    def test_short_structural_colon_leadin_is_not_counted_as_uncited_claim(self):
        text='訊號強度正常不代表吞吐量一定正常。[S1]\n\n建議依下列順序排查：\n\n1. 確認頻寬設定。[S1]'
        report=citation_check(text,[{'content':'訊號強度正常不代表吞吐量一定正常。確認頻寬設定。'}])
        self.assertFalse(report['flagged'])
        self.assertEqual(report['summary']['claims'],report['summary']['claims_cited'])
        # Factual/numeric/causal colon lines remain strict claims
        for bad in ('高溫導致設備失效：','Bias 99 V：','設備已通過：'):
            self.assertTrue(citation_check(bad+'\n\n確認頻寬設定。[S1]',[{'content':'確認頻寬設定。'}])['flagged'],bad)

    def test_threshold_without_product_data_is_still_invalid(self):
        passages=[{'content':'Bias 1.8 V'},{'content':'假設門檻 2 V','evidence_kind':'user_condition'}]
        self.assertTrue(citation_check('未達本輪假設門檻 2 V。[S2]',passages)['flagged'])
        self.assertTrue(citation_check('實測 Bias 2 V。[S2]',passages)['flagged'])
        self.assertTrue(citation_check('不是文件規格，而是實測 Bias 2 V。[S2]',passages)['flagged'])
        self.assertFalse(citation_check('本輪指定的假設條件為 Bias 門檻 2 V，該條件不是文件規格或實測結果。[S2]',passages)['flagged'])
        self.assertFalse(citation_check('| 產品 | 判定 |\n| --- | --- |\n| DEV | PASS；Bias ≥ 2 V [S1][S2] |',passages)['flagged'])
        self.assertFalse(citation_check('FAIL；Bias 為 1.8 V，低於 2 V 門檻。[S1][S2]',passages)['flagged'])


class EfficientRepair(unittest.TestCase):
    setUp=binding.RepairBinding.setUp
    run_answer=binding.RepairBinding.run_answer

    def test_local_repair_preserves_independently_valid_content_and_followups(self):
        first='Bias: 99 V。[S1]\n\nChannels: 17 active channels。[S1]\n追問：請說明通道配置的限制'
        r=self.run_answer([first,'Bias: 1.8 V。[S1]'])
        self.assertEqual(len(self.calls),2)
        self.assertEqual(r['citation_repair']['scope'],'block')
        self.assertEqual(r['citation_repair']['status'],'corrected')
        self.assertIn('Channels: 17 active channels。[S1]',r['answer_main'])
        self.assertFalse(r['grounding']['flagged'])
        self.assertIn('僅輸出此段落',self.calls[1][-1]['content'])

    def test_local_repair_cannot_replace_the_answer_or_add_unverified_values(self):
        first='Bias: 99 V。[S1]\n\nChannels: 17 active channels。[S1]'
        r=self.run_answer([first,'Bias: 88 V。[S1]\n\nInjected: 555 V。[S1]'])
        self.assertEqual(r['citation_repair']['status'],'verified_partial')
        self.assertNotIn('99 V',r['answer_main']);self.assertNotIn('555 V',r['answer_main'])
        self.assertIn('Channels: 17 active channels',r['answer_main'])
        self.assertFalse(r['grounding']['flagged'])

    def test_budget_fallback_returns_only_independently_verified_blocks(self):
        budget=RagBudget();budget.reserve([],512,0)
        r=self.run_answer(['Bias: 99 V。[S1]\n\nChannels: 17 active channels。[S1]'],budget=budget)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(r['stop_reason'],'verified_partial_answer')
        self.assertIn('部分回答',r['answer_main']);self.assertNotIn('99 V',r['answer_main'])
        self.assertFalse(r['grounding']['flagged']);self.assertTrue(r['citation_warnings'])
        self.assertEqual(r['extension']['followups'],[])

    def test_removed_premise_cannot_leave_an_orphaned_conclusion(self):
        budget=RagBudget();budget.reserve([],512,0)
        r=self.run_answer(['Bias: 99 V。[S1]\n\n因此 Bias: 1.8 V。[S1]'],budget=budget)
        self.assertNotIn('因此',r['answer_main']);self.assertNotIn('99 V',r['answer_main'])
        self.assertNotEqual(r['citation_repair']['status'],'verified_partial')

    def test_timeout_uses_remaining_global_budget_for_acl_and_verified_partial(self):
        ticks=[0];budget=RagBudget(clock=lambda:ticks[0])
        def progress(call):
            if call==2:ticks[0]=86
        r=self.run_answer(['Bias: 99 V。[S1]\n\nChannels: 17 active channels。[S1]',RuntimeError('timeout')],budget=budget,callback=progress)
        self.assertEqual(r['citation_repair']['status'],'verified_partial')
        self.assertGreater(r['budget']['remaining_seconds'],0)
        self.assertFalse(r['grounding']['flagged'])

    def test_revocation_still_blocks_partial_delivery(self):
        from src.knowledge_access import AccessDenied
        first='Bias: 99 V。[S1]\n\nChannels: 17 active channels。[S1]'
        with patch.object(type(self.context),'revalidate',side_effect=AccessDenied('KM_SUBJECT_REVOKED')):
            with self.assertRaises(AccessDenied):self.run_answer([first])

    def test_substantive_vs_advisory_and_direct_conclusion_retention(self):
        from src.zone_pages.agent import TaskStore
        from tests.knowledge_access import test_phase4_rag as fixtures
        r=self.run_answer(['不能保證單一調整即可達標。\n\nBias 為 1.8 V。[S1]\n\n**工程改善建議**\n\n建議先固定條件進行對照重測。'])
        self.assertEqual(len(self.calls),1)
        self.assertIn('不能保證單一調整即可達標',r['answer_main'])
        self.assertIn('工程改善建議',r['answer_main'])
        self.assertIn('建議先固定條件進行對照重測',r['answer_main'])
        self.assertEqual(r['grounding']['status'],'source_referenced')
        store=TaskStore(fixtures.Redis());store.save('adv',r)
        loaded=store.get('adv',owner={'user_id':'u'})
        self.assertEqual(loaded['grounding']['status'],'source_referenced')
        self.assertEqual(loaded['grounding']['flagged'],[])
        # Substantive ungrounded causal claim must still be pruned/blocked.
        r_bad=self.run_answer(['Bias 為 1.8 V。[S1]\n\n高溫導致設備失效。'])
        self.assertEqual(r_bad['citation_repair']['status'],'filtered_uncited_prose')
        self.assertNotIn('高溫導致設備失效',r_bad['answer_main'])
        r_bad2=self.run_answer(['高溫導致設備失效。\n\n因此 Bias 為 1.8 V。[S1]','高溫導致設備失效。\n\n因此 Bias 為 1.8 V。[S1]'])
        self.assertEqual(len(self.calls),2)
        self.assertNotIn('高溫導致設備失效',r_bad2['answer_main'])

    def test_repaired_draft_passing_substantive_checks_is_preferred_over_partial_truncation(self):
        first='Bias: 99 V。[S1]\n\n**工程改善建議**\n\n建議固定測試條件。'
        repaired='Bias: 1.8 V。[S1]\n\n**工程改善建議**\n\n建議固定測試條件。\n\nChannels: 17 active channels。[S1]'
        r=self.run_answer([first,repaired])
        self.assertEqual(r['citation_repair']['status'],'corrected')
        self.assertIn('1.8 V',r['answer_main'])
        self.assertIn('工程改善建議',r['answer_main'])
        self.assertNotIn('部分回答',r['answer_main'])


class PromptAndEvidenceSlimming(unittest.TestCase):
    def test_passage_evidence_strips_pdf_boilerplate_and_deduplicates_summary(self):
        from src.zone_pages.agent import passage_evidence
        p={
            'content':'## PDF 頁面 1\n- 頁面快照引用：asset://pdf/source-synthetic/pages/page-001.png\n- 頁面文字：\nDEV-A100 DL 850 Mbps\nUL 320 Mbps\n',
            'compiled_summary':'DEV-A100 DL 850 Mbps\nUL 320 Mbps\n額外限制：僅供模擬',
        }
        ev=passage_evidence(p)
        self.assertNotIn('asset://pdf/',ev)
        self.assertNotIn('PDF 頁面',ev)
        self.assertNotIn('頁面文字',ev)
        self.assertEqual(ev.count('DEV-A100 DL 850 Mbps'),1)
        self.assertIn('額外限制：僅供模擬',ev)
        # When summary is 100% covered by content, do not append duplicate summary block.
        p_dup={**p,'compiled_summary':'DEV-A100 DL 850 Mbps\nUL 320 Mbps'}
        self.assertNotIn('入庫原文要點',passage_evidence(p_dup))

    def test_conditional_prompt_sections_and_dead_constants_removed(self):
        import src.zone_pages.agent as agent_mod
        for dead in ('GRAPH_WORDS','NUMERIC','METADATA','DIRECT'):
            self.assertFalse(hasattr(agent_mod,dead),dead)
        agent=agent_mod.ZoneAgent(None,None)
        plain=agent._messages('WiFi','排查連線原因',[],[{'source':'手冊','location_label':'p1','content':'內容'}])[0]['content']
        self.assertNotIn('測試數據彙總',plain)
        self.assertNotIn('產品證據與門檻規則',plain)
        self.assertNotIn('公式格式：',plain)
        self.assertNotIn('前輪內容僅供談話指涉',plain)
        with_stats=agent._messages('產品驗證專區','比較統計',[],
            [{'source':'測試數據彙總','location_label':'DB','evidence_kind':'database_calculation','content':'DL 10 Mbps'}])[0]['content']
        self.assertIn('測試數據彙總',with_stats)
        self.assertIn('產品證據與門檻規則',with_stats)
        with_formula=agent._messages('WiFi','請列出詳細計算公式與數值推導',[],[])[0]['content']
        self.assertIn('公式格式：',with_formula)


class RepairWindow(unittest.TestCase):
    def test_repair_deadline_does_not_extend_or_disable_global_acl_deadline(self):
        ticks=[0];budget=RagBudget(clock=lambda:ticks[0])
        with budget.completion_window():
            _,remaining=budget.reserve([],512,0);self.assertEqual(remaining,85)
            ticks[0]=86
            with self.assertRaises(RagBudgetExceeded):budget.reserve([],512,0)
            budget.check()  # Finalization has time; normal source gates still run.
        self.assertEqual(budget.model_deadline,budget.deadline)
        ticks[0]=91
        with self.assertRaises(RagBudgetExceeded):budget.check()

    def test_transport_timeout_leaves_the_original_authority_deadline_intact(self):
        import requests
        from src.web_api.openai_compatible_client import OpenAICompatibleClient,rag_budget
        ticks=[0];budget=RagBudget(clock=lambda:ticks[0]);budget.reserve([],512,0)
        def timeout(*args,**kwargs):
            self.assertEqual(kwargs['timeout'],5)
            ticks[0]=86
            raise requests.Timeout('synthetic timeout')
        with patch.dict('os.environ',{'EFFICIENCY_TEST_KEY':'fixture'}),patch('requests.post',side_effect=timeout) as post,rag_budget(budget):
            client=OpenAICompatibleClient('approved','https://model.example.test/v1',timeout=60,api_key_env='EFFICIENCY_TEST_KEY')
            ticks[0]=80
            with budget.completion_window():
                with self.assertRaises(RuntimeError):client.chat([])
                with self.assertRaises(RagBudgetExceeded):client.chat([])
            self.assertEqual(post.call_count,1)
            budget.check()
            self.assertEqual(budget.deadline,90)


if __name__=='__main__':unittest.main()
