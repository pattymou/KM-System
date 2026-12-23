"""Structural roles and suggestion language; no model/network/account required."""
import unittest
from src.zone_pages.agent import citation_check, grounding, novel_followups, ZoneAgent
import test_citation_binding as binding


class StructureRoles(unittest.TestCase):
    def check(self, answer, names=('9Q NR Reference', 'Scope-X82')):
        return citation_check(answer,[{'source':name,'original_file_name':name+'.pdf','content':'Power: 23 dBm. '+name} for name in names])

    def test_nominal_markdown_headings_do_not_become_factual_claims(self):
        value=self.check('## 兩份資料可支持的共同判斷\nPower: 23 dBm。[S1]\n## 仍缺少的證據\n## 工程推論／待驗證\n## Sources and applicability')
        self.assertEqual(value['status'],'source_referenced');self.assertFalse(value['flagged'])

    def test_arbitrary_numeric_source_names_are_labels_in_a_source_column(self):
        for name in ['9Q NR Reference','12Z modulation manual','PHY 7.3 operating note']:
            value=self.check('| 文件 | 記載功率 |\n|---|---|\n| 《'+name+'》 | 23 dBm [S1] |',names=(name,))
            self.assertFalse(value['flagged'],value);self.assertEqual(value['summary']['values'],1)

    def test_numbered_source_subheadings_keep_their_identity_role(self):
        for marker in ['1.','2. ','3)']:
            value=self.check('### '+marker+'《9Q NR Reference》\nPower: 23 dBm。[S1]')
            self.assertFalse(value['flagged'],value)

    def test_technical_identity_cell_is_not_a_measurement_but_must_match_its_source(self):
        value=self.check('| 技術名稱 | 說明 |\n|---|---|\n| 9Q NR Reference [S1] | Power: 23 dBm [S1] |')
        self.assertFalse(value['flagged'],value)
        bad=self.check('| 文件名稱 | 功率 |\n|---|---|\n| 9Q NR Reference [S2] | 23 dBm [S2] |')
        self.assertTrue(bad['flagged'])

    def test_quoted_source_title_in_prose_does_not_supply_measurement_operands(self):
        self.assertFalse(self.check('《9Q NR Reference》記載 Power: 23 dBm。[S1]')['flagged'])
        self.assertTrue(self.check('《9Q NR Reference》記載 Power: 99 dBm。[S1]')['flagged'])

    def test_substantive_headings_keep_citation_and_value_checks(self):
        for heading in ['## 輸出功率為 99 dBm [S1]','## This device supports beam steering','## 本設備已通過驗收','## 本設備不支援雙工','## 測試失敗','## 設備發生故障','## RF throughput decreased']:
            self.assertTrue(self.check(heading)['flagged'],heading)

    def test_a_source_name_does_not_exempt_an_assertive_heading_or_measurement_column(self):
        self.assertTrue(self.check('## 輸出功率為 99 dBm',names=('輸出功率為 99 dBm',))['flagged'])
        self.assertTrue(self.check('| Metric | Note |\n|---|---|\n| Bias 99 dBm | — |',names=('Bias 99 dBm',))['flagged'])

    def test_numeric_headers_and_first_column_measurements_remain_strict(self):
        for answer in ['| 門檻 99 dBm | 值 |\n|---|---|','| 功率 | 備註 |\n|---|---|\n| 99 dBm | — |','## 99 dBm']:
            self.assertTrue(self.check(answer)['flagged'],answer)

    def test_english_conjunctions_and_auxiliaries_are_not_measurement_units(self):
        passage=[{'source':'Synthetic run note','content':'trial 1 = 23 dBm; trial 2 = 24 dBm.'}]
        good='Specific gaps are:\nTrial 1 and trial 2 are 23 and 24 dBm. [S1]'
        self.assertFalse(citation_check(good,passage)['flagged'])
        self.assertTrue(citation_check(good.replace('23 and','99 and'),passage)['flagged'])
        self.assertTrue(citation_check(good.replace('24 dBm','24 GHz'),passage)['flagged'])
        for auxiliary in ['has','have','had','was','were','will','could']:
            self.assertFalse(citation_check('Trial 2 '+auxiliary+' no result. [S1]',passage)['flagged'])
        self.assertTrue(citation_check('Trial 2: 23 A. [S1]',passage)['flagged'])

    def test_unrecognized_name_cannot_hide_a_number_in_a_source_column(self):
        value=self.check('| 文件 | 記載功率 |\n|---|---|\n| 《99Z Unknown》 | 23 dBm [S1] |')
        self.assertTrue(value['flagged'])


class StructureRepair(unittest.TestCase):
    setUp=binding.RepairBinding.setUp
    run_answer=binding.RepairBinding.run_answer
    # Reuse the original bounded correction harness without running its cases twice.
    def test_structural_headings_do_not_spend_a_correction_call(self):
        r=self.run_answer(['## 尚待補齊的證據\nBias: 1.8 V。[S1]\n## Engineering interpretation'])
        self.assertEqual(len(self.calls),1);self.assertEqual(r['citation_repair']['status'],'not_needed')


class FollowupLanguage(unittest.TestCase):
    def test_followup_markers_are_removed_without_changing_main_citations(self):
        values=novel_followups(['Please explain limitations. [S1]','Please explain limitations. [S2]'],
            'Please describe the instrument.',[],answer='Power 23 dBm [S1]',evidence=[{'source':'Scope-X82','content':'Power 23 dBm; limitations.'}])
        self.assertEqual(values,['Please explain limitations.'])

    def test_prompt_applies_current_language_to_every_suggestion(self):
        agent=ZoneAgent(None,None)
        for question,language in [('What limitations still apply?','English'),('請用英文說明限制。','English'),('Please answer in Traditional Chinese.','Traditional Chinese')]:
            system=agent._messages('設備','舊的中文主題',[],[],response_question=question)[0]['content']
            self.assertIn('Response language: '+language,system)
            self.assertIn('every follow-up',system)

    def test_wrong_script_is_not_replayed_as_a_current_language_suggestion(self):
        values=novel_followups(['請整理限制 [S1]','Please explain the limitations. [S1]'],
            'What limitations still apply?',[],evidence=[{'source':'測試說明','content':'Limitations apply.'}])
        self.assertEqual(values,['Please explain the limitations.'])

    def test_quoted_titles_and_kana_do_not_force_chinese_response_language(self):
        from src.zone_pages.agent import response_language
        self.assertEqual(response_language('Please explain 《測試說明》.'),'English')
        self.assertEqual(response_language('この資料の制限を説明してください。'),'Japanese')
        self.assertEqual(response_language('請說明 What-if 條件。'),'Traditional Chinese')
        self.assertEqual(novel_followups(['Please list the limitations.'],'Please explain 《測試說明》.',[],evidence=[{'source':'測試說明','content':'Limitations apply.'}]),['Please list the limitations.'])

    def test_source_names_keep_their_original_language(self):
        value='Please list the limitations in 《測試說明》. [S1]'
        self.assertEqual(novel_followups([value],'Please explain the instrument.',[],evidence=[{'source':'測試說明','content':'Limitations apply.'}]),['Please list the limitations in 《測試說明》.'])


if __name__=='__main__':unittest.main()
