"""Executable knowledge suggestions; synthetic authorized RAG fixtures only."""
import unittest

from src.zone_pages.agent import ZoneAgent, TaskStore
import test_phase4_rag as fixtures


class ExtensionActions(unittest.TestCase):
    setUp = fixtures.RagTests.setUp

    def ask(self, reply, question='說明設備', previous=None):
        self.model.return_value = reply
        value = ZoneAgent(self.catalog, self.model).answer(
            task_id='extension', zone_label='設備', zone_names=['設備'],
            question=question, history=[], owner={'user_id':'u'}, file_records={},
            emit=lambda _:None, trusted_previous=previous)
        store = TaskStore(fixtures.Redis()); store.save('extension', value)
        return store.get('extension', owner={'user_id':'u'})

    def test_assistant_offers_become_user_instructions_without_another_model_call(self):
        result = self.ask('Power: 23 dBm。[S1]\n追問：是否需要我一併整理測試參數與操作步驟？｜是否要整理成表格格式？')
        self.assertEqual(result['extension']['followups'],
                         ['請整理測試參數與操作步驟。', '請整理成表格格式。'])
        self.model.assert_called_once()

    def test_english_offers_are_actions_and_real_knowledge_questions_remain_questions(self):
        result = self.ask('Power: 23 dBm。[S1]\n追問：Would you like me to explain the limitations?｜這個單位是否代表功率？')
        self.assertEqual(result['extension']['followups'],
                         ['Please explain the limitations.', '這個單位是否代表功率？'])

    def test_empty_and_ambiguous_confirmations_are_not_padded(self):
        result = self.ask('Power: 23 dBm。[S1]\n追問：是否需要我協助？｜要不要繼續？')
        self.assertEqual(result['extension']['followups'], [])

    def test_sentence_final_confirmation_particle_does_not_survive_conversion(self):
        result = self.ask('Power: 23 dBm。[S1]\n追問：需要我整理測試限制嗎？｜請告訴我有哪些限制')
        self.assertEqual(result['extension']['followups'], ['請整理測試限制。','請告訴我有哪些限制'])

    def test_normalized_duplicates_and_already_answered_format_are_removed(self):
        result = self.ask('| 指標 | 值 |\n|---|---|\n| Power | 23 dBm。[S1] |\n追問：是否要整理成表格格式？｜請整理測試限制｜請整理測試限制？')
        self.assertEqual(result['extension']['followups'], ['請整理測試限制'])

    def test_unsupported_document_and_model_are_not_advertised(self):
        result = self.ask('Power: 23 dBm。[S1]\n追問：請整理《不存在的校正報告.pdf》｜請比較 UNKNOWN-X999 與現有設備｜請整理測試限制')
        self.assertEqual(result['extension']['followups'], ['請整理測試限制'])

    def test_no_evidence_does_not_advertise_sources_or_actions(self):
        self.search.return_value = []
        result = self.ask('不應被呼叫。\n追問：請整理測試參數')
        self.assertEqual(result['extension']['followups'], [])
        self.model.assert_not_called()

    def test_clicked_instruction_uses_existing_context_and_returns_the_result(self):
        first = self.ask('Power: 23 dBm。[S1]\n追問：是否需要我整理測試限制？')
        question = first['extension']['followups'][0]
        self.assertEqual(question, '請整理測試限制。')
        self.model.reset_mock()
        second = self.ask('文件只列功率，缺少測試限制。[S1]', question, first)
        self.assertTrue(second['evidence_summary']['previous_result_reused'])
        self.assertIn('缺少測試限制', second['answer_main'])
        self.model.assert_called_once()

    def test_cached_offer_is_sanitized_after_existing_source_revalidation(self):
        result = self.ask('Power: 23 dBm。[S1]')
        result['extension']['followups'] = ['是否需要我整理測試限制？']
        store = TaskStore(fixtures.Redis()); store.save('old', result)
        value = store.get('old', owner={'user_id':'u'})
        self.assertEqual(value['extension']['followups'], ['請整理測試限制。'])


if __name__ == '__main__':
    unittest.main()
