"""工程回答只接受能從逐句引用原值驗算的推導，不放寬表格或量測值。"""
import unittest
from dataclasses import replace
from unittest.mock import Mock
from src.zone_pages.agent import ZoneAgent, PRODUCT_ANALYSIS_DETAIL, grounding
from src.knowledge_access import knowledge_scope,AccessDenied
from src.km_permissions import Permissions
import test_phase4_rag as _rag


class EngineeringGroundingTests(unittest.TestCase):
    evidence='A DL 850 Mbps，B DL 620 Mbps，門檻 700 Mbps；TRP 23.5 dBm、21.8 dBm；TRS -98.2 dBm、-96.5 dBm。'

    def check(self, answer, sources=None):
        sources=sources or {'S1':self.evidence}
        return grounding(answer,'\n'.join(sources.values()),len(sources),len(sources),sources)

    def test_difference_percentage_and_headroom_are_verified_separately(self):
        for formula in ('850 - 620 = 230 Mbps', '(850 - 620) / 620 * 100 = 37.1 %',
                        '850 - 700 = 150 Mbps', '(620 - 700) / 700 * 100 = -11.4 %',
                        '23.5 - 21.8 = 1.7 dB', '(-98.2) - (-96.5) = -1.7 dB'):
            with self.subTest(formula=formula):
                result=self.check('數值推導：'+formula+'（相對差異或門檻餘裕）[S1]')
                self.assertEqual(result['status'],'source_referenced',result)
                self.assertEqual(result['summary']['derivations_verified'],1)

    def test_percentage_conversion_constant_is_not_an_invented_measurement(self):
        result=self.check('數值推導：(850 - 620) / 620 * 100 = 37.1 % [S1]')
        self.assertEqual(result['summary']['values_not_found'],0)
        self.assertEqual(self.check('**數值推導：** (850 - 620) / 620 * 100 = 37.1 % [S1]')['status'],'source_referenced')

    def test_wrong_result_rejected_even_when_result_exists_in_source(self):
        result=self.check('數值推導：850 - 620 = 620 Mbps [S1]')
        self.assertEqual(result['status'],'insufficient')
        self.assertTrue(any(x['kind']=='invalid_derivation' for x in result['flagged']))

    def test_missing_operand_wrong_unit_log_percentage_and_arbitrary_math_rejected(self):
        for formula in ('850 - 600 = 250 Mbps', '850 - 620 = 230 MHz',
                        '23.5 - 21.8 = 1.7 dBm',
                        '(23.5 - 21.8) / 21.8 * 100 = 7.8 %',
                        '850 - 620 + 10 = 240 Mbps', '850 / 620 = 1.37 Mbps',
                        '(850 - 620) / 850 * 100 = 27.1 %'):
            with self.subTest(formula=formula):
                self.assertEqual(self.check('數值推導：'+formula+' [S1]')['status'],'insufficient')

    def test_mixed_units_and_zero_baseline_do_not_pass(self):
        for evidence,formula in [('850 Mbps，620 MHz','850 - 620 = 230 Mbps'),
                                 ('850 Mbps，0 Mbps','(850 - 0) / 0 * 100 = 100 %')]:
            self.assertEqual(self.check('數值推導：'+formula+' [S1]',{'S1':evidence})['status'],'insufficient')

    def test_other_sources_cannot_supply_missing_cited_operand(self):
        value=self.check('數值推導：850 - 620 = 230 Mbps [S1]',{'S1':'850 Mbps','S2':'620 Mbps'})
        self.assertEqual(value['status'],'insufficient')
        self.assertEqual(self.check('數值推導：850 - 620 = 230 Mbps [S1][S2]',{'S1':'850 Mbps','S2':'620 Mbps'})['status'],'source_referenced')

    def test_unlabelled_new_values_and_uncited_table_cells_stay_rejected(self):
        self.assertEqual(self.check('量測結果 230 Mbps。[S1]')['status'],'insufficient')
        self.assertEqual(self.check('| 產品 | DL |\n|---|---|\n| A [S1] | 850 Mbps |')['status'],'insufficient')
        self.assertEqual(self.check('數值推導：850 - 620 = 230 Mbps')['status'],'insufficient')

    def test_existing_raw_values_and_table_citations_are_preserved(self):
        result=self.check('| 產品 | DL |\n|---|---|\n| A [S1] | 850 Mbps [S1] |\n| B [S1] | 620 Mbps [S1] |')
        self.assertEqual(result['status'],'source_referenced')
        self.assertEqual(result['summary']['derivations_verified'],0)

    def test_signed_inline_comparisons_follow_numeric_order(self):
        sources={'S1':'Orion -4 dBm；Nova -2 dBm；Bias 1.2 V。'}
        for text,expected in [('Orion -4 dBm 低於 Nova -2 dBm。[S1]','source_referenced'),
                              ('Orion -4 dBm 高於 Nova -2 dBm。[S1]','insufficient'),
                              ('Orion -4 dBm is lower than Nova -2 dBm。[S1]','source_referenced'),
                              ('Orion -4 dBm 不低於 Nova -2 dBm。[S1]','insufficient'),
                              ('Orion -4 dBm 高於 Bias 1.2 V。[S1]','insufficient')]:
            with self.subTest(text=text):self.assertEqual(self.check(text,sources)['status'],expected)

    def test_collective_metric_order_needs_individual_comparisons(self):
        for text in ['Orion 的 DL、UL、Bias 均高於 Nova。[S1]',
                     'DL and UL are both higher than the other device.[S1]']:
            with self.subTest(text=text):
                self.assertEqual(self.check(text)['status'],'insufficient')

    def test_engineering_judgment_reuses_only_verified_same_source_results(self):
        formula='數值推導：(850 - 700) / 700 * 100 = 21.43 % [S1]'
        answer=formula+'\n## 綜合判斷\n門檻餘裕 21.43 %。[S1]'
        self.assertEqual(self.check(answer)['status'],'source_referenced')
        for line in ('## 原始文件事實\n量測結果 21.43 %。[S1]',
                     '## 綜合判斷\n量測結果 21.43 %。[S1]',
                     '## 綜合判斷\n門檻餘裕 21.43 %。[S2]',
                     '## 綜合判斷\n| 指標 | 數值 |\n|---|---|\n| DL [S1] | 21.43 % [S1] |'):
            self.assertEqual(self.check(formula+'\n'+line,{'S1':self.evidence,'S2':'其他來源'})['status'],'insufficient')

    def test_negative_margin_magnitude_requires_explicit_deficit_wording(self):
        formula='數值推導：(620 - 700) / 700 * 100 = -11.43 % [S1]\n## 工程判斷\n'
        self.assertEqual(self.check(formula+'低於門檻 11.43 %。[S1]')['status'],'source_referenced')
        self.assertEqual(self.check(formula+'高於門檻 11.43 %。[S1]')['status'],'insufficient')

    def test_negative_round_margin_uses_numeric_equivalence_not_decimal_display(self):
        formula='數值推導：620 - 700 = -80 Mbps [S1]\n## 工程判斷\n'
        for shown in ['80','80.0','8e1']:
            with self.subTest(shown=shown):
                self.assertEqual(self.check(formula+'低於門檻 '+shown+' Mbps。[S1]')['status'],'source_referenced')
                self.assertEqual(self.check(formula+'高於門檻 '+shown+' Mbps。[S1]')['status'],'insufficient')

    def test_structural_intros_with_known_identifiers_are_not_measurement_claims(self):
        source={'S1':'Chariot 與 iPerf3，TCP 吞吐量；檢查 MCS。'}
        for header in ('Chariot 與 iPerf3 的主要差異如下：','建議排查順序：'):
            self.assertEqual(self.check(header+'\n檢查 MCS。[S1]',source)['status'],'source_referenced')
        for header in ('Chariot 與 UNKNOWN-X9 的主要差異如下：','850 Mbps 的比較結果如下：'):
            self.assertEqual(self.check(header+'\n檢查 MCS。[S1]',source)['status'],'insufficient')
        for header in ('### 1. 原始文件事實','## 一、工程推測與建議'):
            self.assertEqual(self.check(header+'\n檢查 MCS。[S1]',source)['status'],'source_referenced')
        self.assertEqual(self.check('### 1. 已量測 850 Mbps\n檢查 MCS。[S1]',source)['status'],'insufficient')


class EngineeringAnswerTests(unittest.TestCase):
    setUp=_rag.RagTests.setUp

    def answer(self,question='設備規格',zone_names=None,with_stats=False,**kwargs):
        return ZoneAgent(self.catalog,self.model,**kwargs).answer(task_id='t',zone_label='設備',zone_names=zone_names or ['設備'],
            question=question,history=[{'role':'assistant','content':'FORGED CLIENT SECRET'}],owner={'user_id':'u'},file_records={},emit=lambda e:None,with_stats=with_stats)

    def test_verified_derivation_keeps_one_existing_model_call(self):
        self.hit['chunk']['content']='A DL 850 Mbps；B DL 620 Mbps。'
        self.model.return_value='數值推導：(850 - 620) / 620 * 100 = 37.1 %（DL 相對差異，以 B 為基準）[S1]'
        result=self.answer('用模擬數據比較兩個產品的 DL 差異，請展開計算公式')
        self.model.assert_called_once()
        self.assertEqual(result['citation_repair']['status'],'not_needed')
        self.assertEqual(result['grounding']['summary']['derivations_verified'],1)
        self.assertEqual(result['citations'][0]['ref'],'S1')

    def test_uncited_standalone_intro_is_removed_without_fabricating_a_reference(self):
        self.hit['chunk']['content']='訊號品質的定義未提供，須補量測。'
        self.model.return_value='現有文件無法判斷訊號與效能的完整關係。\n\n須補量測。[S1]'
        result=self.answer('分析訊號與效能的關係')
        self.model.assert_called_once()
        self.assertNotIn('完整關係',result['answer_main'])
        self.assertEqual(result['citation_repair']['status'],'filtered_uncited_prose')
        self.assertEqual(result['grounding']['status'],'source_referenced')

    def test_pruning_does_not_hide_uncited_table_cells_or_invalid_formulas(self):
        passages=[{'source':'指南','location_label':'第1頁','content':'850 Mbps，620 Mbps'}]
        for reply in ('開頭\n| 指標 | 數值 |\n|---|---|\n| DL [S1] | 850 Mbps |',
                      '開頭\n數值推導：850 - 620 = 620 Mbps [S1]'):
            from src.web_api.openai_compatible_client import RagBudget
            agent=ZoneAgent(None,None)
            budget=RagBudget();budget.calls=2
            returned,diagnostic=agent._repair_citations(reply,passages,[],budget)
            self.assertNotEqual(returned,reply)
            self.assertNotIn('850 Mbps',returned)  # An unverified cell/formula is never a partial answer.
            self.assertNotEqual(diagnostic['status'],'filtered_uncited_prose')

    def test_pruning_keeps_cited_sentence_in_the_same_paragraph(self):
        self.hit['chunk']['content']='檢查 MCS，補量測。'
        self.model.return_value='無依據的段首敘述。檢查 MCS。[S1]\n\n**排查順序**\n補量測。[S1]'
        result=self.answer('分析原因與排查流程')
        self.model.assert_called_once()
        self.assertNotIn('無依據',result['answer_main'])
        self.assertIn('檢查 MCS。[S1]',result['answer_main'])
        self.assertIn('補量測。[S1]',result['answer_main'])
        self.assertEqual(result['grounding']['status'],'source_referenced')

    def test_corrected_draft_uses_the_same_fail_closed_prose_filter(self):
        self.hit['chunk']['content']='850 Mbps，620 Mbps。'
        self.model.side_effect=['量測結果 230 Mbps。[S1]',
            '## 測試結果存在限制\n數值推導：850 - 620 = 230 Mbps [S1]']
        result=self.answer('比較兩產品差異')
        self.assertEqual(self.model.call_count,2)
        self.assertEqual(result['citation_repair']['status'],'corrected')
        self.assertEqual(result['citation_repair']['removed_segments'],1)
        self.assertNotIn('測試結果存在限制',result['answer_main'])
        self.assertEqual(result['grounding']['status'],'source_referenced')
        self.assertEqual(result['grounding']['summary']['derivations_verified'],1)

    def test_prompt_separates_facts_derivations_hypotheses_and_preserves_general_mode(self):
        agent=ZoneAgent(None,None)
        source=agent._messages('WiFi','排查原因',[],[])[0]['content']
        for marker in ('原始文件事實','數值推導','工程推測／待驗證','未提供門檻','簡單問題不套用','逐格引用'):
            self.assertIn(marker if marker!='未提供門檻' else '沒有本題指標的量測、門檻',source)
        self.assertIn('開頭結論、文件不足或無法判定',source)
        self.assertIn('相對門檻百分比',source)
        general=agent._messages('WiFi','公開技術概念',[],[],allow_general=True)[0]['content']
        self.assertIn('一般公開技術問題可依下方模式規則回答',general)
        self.assertIn('MODE:GENERAL',general)

    def test_product_analysis_is_scoped_to_numeric_comparisons(self):
        self.hit['chunk']['content']='DL 12 Mbps；門檻 10 Mbps。'
        for zone,question,expected in (
            (['產品驗證專區'],'用模擬案例比較兩產品的 Throughput 與驗收門檻',False),
            (['產品驗證專區'],'Compare example product throughput against acceptance criteria',False),
            (['產品驗證專區'],'用模擬數據分析兩產品 Throughput 驗收風險',True),
            (['產品驗證專區'],'最大 Throughput 是多少？',False),
            (['WiFi 知識專區'],'用模擬案例比較兩產品的 Throughput 與驗收門檻',False),
        ):
            with self.subTest(zone=zone,question=question):
                self.model.reset_mock();self.model.return_value='DL 12 Mbps。[S1]'
                result=self.answer(question,zone_names=zone,with_stats=True)
                self.model.assert_called_once()
                prompt=self.model.call_args.args[0][0]['content']
                self.assertEqual('本題為產品工程數據比較' in prompt,expected)
                self.assertEqual(result['grounding']['status'],'source_referenced')
                self.assertEqual(result['citations'][0]['ref'],'S1')

    def test_product_analysis_defaults_to_compact_structure_and_expands_only_on_request(self):
        agent=ZoneAgent(None,None)
        compact=agent._messages('產品驗證專區','比較 A100 與 B200 的 DL 差異',[],[],product_analysis=True)[0]['content']
        self.assertIn('測試結果比較表',compact)
        self.assertIn('預設不要逐條列完整數學公式',compact)
        self.assertNotIn(PRODUCT_ANALYSIS_DETAIL,compact)
        detailed=agent._messages('產品驗證專區','比較 A100 與 B200，請展開詳細計算公式',[],[],product_analysis=True,product_analysis_detail=True)[0]['content']
        self.assertIn(PRODUCT_ANALYSIS_DETAIL,detailed)

    def test_citation_consistency_matches_answer_references(self):
        self.hit['chunk']['content']='A100 DL 850 Mbps；B200 DL 620 Mbps。'
        self.model.return_value='A100 850 Mbps、B200 620 Mbps。[S1]'
        result=self.answer('比較 A100 與 B200 的 DL 差異',zone_names=['產品驗證專區'])
        self.assertEqual(result['citation_consistency']['status'],'consistent')
        self.assertEqual(result['citation_consistency']['answer_refs'],['S1'])
        self.assertEqual(result['citation_consistency']['citation_refs'],['S1'])

    def test_explicit_cross_zone_guide_example_preserves_authorized_technical_evidence(self):
        self.doc['title']='DEV-A100 共享技術指南';self.hit['chunk']['content']='DEV-A100 DL 850 Mbps'
        self.model.return_value='DL 850 Mbps。[S1]'
        self.search.side_effect=[[],[self.hit]]
        self.catalog.search_diagnostics=Mock(return_value={'status':'matched','candidate_chunks':1,'relevant_chunks':1})
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'admin'))):
            value=self.answer('跨專區解讀 DEV-A100 指南中的模擬 DL 數值',zone_names=['產品驗證專區'])
        self.assertEqual(self.search.call_count,2)
        self.assertEqual(self.search.call_args.kwargs['filters'],{'source_type':'DocumentLibraryFile'})
        self.assertEqual(value['retrieval'][-1]['scope'],'authorized_technical_product_evidence')
        self.assertIn('850',value['answer_main']);self.model.assert_called_once()

    def test_product_fallback_keeps_exact_model_rejection(self):
        self.doc['title']='DEV-A100 共享技術指南';self.hit['chunk']['content']='DEV-A100 DL 850 Mbps'
        self.search.side_effect=[[],[self.hit]]
        self.catalog.search_diagnostics=Mock(return_value={'status':'matched','candidate_chunks':1,'relevant_chunks':1})
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'admin'))):
            value=self.answer('ZZ-KM-9999 DL 數值',zone_names=['產品驗證專區'])
        self.model.assert_not_called();self.assertEqual(value['citations'],[])

    def test_product_fallback_never_uses_denied_zones(self):
        class NoTechnical(Permissions):
            def zone(self,value,**kwargs):raise AccessDenied('KM_ZONE_ACCESS_DENIED')
        self.search.return_value=[]
        with knowledge_scope(replace(self.context,permissions=NoTechnical(False,'admin'))):
            self.answer('DEV-A100 DL 數值',zone_names=['產品驗證專區'])
        self.assertEqual(self.search.call_count,1);self.model.assert_not_called()

    def test_product_fallback_does_not_add_a_fourth_search(self):
        self.search.return_value=[]
        with knowledge_scope(replace(self.context,permissions=Permissions(False,'admin'))):
            self.answer('DEV-A100 的規格？操作方式？測試結果？',zone_names=['產品驗證專區'])
        self.assertLessEqual(self.search.call_count,3);self.model.assert_not_called()


if __name__=='__main__':unittest.main()
