"""Document-name retrieval using synthetic titles and the existing source fence."""
import unittest

from src.knowledge_access import knowledge_scope
from src.zone_pages.relevance import relevance
from src.zone_pages.views import list_documents
from test_authority import subject
import test_core_engine as core_fixtures
import test_phase4_rag as rag_fixtures


class TitleRelevanceTests(unittest.TestCase):
    def test_numeric_leading_technical_names_remain_complete(self):
        for name in ('8Z', '10GbE', '802.11ax', '3GPP'):
            with self.subTest(name=name):
                self.assertTrue(relevance(name + ' 接線指南', 'Setup instructions',
                                          title=name + ' 接線指南')['accepted'])

    def test_numeric_leading_names_require_literal_boundaries(self):
        self.assertFalse(relevance('10GbE', '110GbE setup', semantic_score=.99)['accepted'])
        self.assertFalse(relevance('8Z', 'Z setup', semantic_score=.99)['accepted'])

    def test_numeric_leading_document_identifiers_are_not_suffixes(self):
        query = '3X-N700.pdf'
        self.assertTrue(relevance(query, 'Setup instructions', title=query)['accepted'])
        self.assertFalse(relevance(query, 'Setup instructions', title='3X-N7000.pdf',
                                   semantic_score=.99)['accepted'])


class TitleCatalogTests(unittest.TestCase):
    setUp = core_fixtures.RetrievalRelevanceTests.setUp
    context = core_fixtures.RetrievalRelevanceTests.context

    def prepare(self, title):
        for point in self.points:
            point.payload['doc_name'] = title if point.payload['doc_name'] == 'shared' else 'Unrelated manual'
            point.payload['content'] = 'Routine setup instructions without the document name.'
        self.client.upsert(self.collection, self.points)

    def test_keyword_and_hybrid_find_a_name_present_only_in_the_title(self):
        title = 'Optical Alignment Guide.pdf'
        self.prepare(title)
        with knowledge_scope(self.context(subject('RD-A'))):
            for mode in ('keyword', 'hybrid'):
                with self.subTest(mode=mode):
                    hits = self.catalog.search(title, ['Wi-Fi'], mode=mode)
                    self.assertEqual([h['doc']['title'] for h in hits], [title])
                    self.assertIn('fulltext', hits[0]['matched_by'])

    def test_numeric_leading_full_title_is_retrievable(self):
        title = '8Z 架構設計手冊'
        self.prepare(title)
        with knowledge_scope(self.context(subject('RD-A'))):
            hits = self.catalog.search(title, ['Wi-Fi'], mode='hybrid')
            self.assertEqual([h['doc']['title'] for h in hits], [title])

    def test_original_filename_is_searchable_when_the_display_title_differs(self):
        title, filename = 'Optical Alignment Reference', '8X-R500.pdf'
        self.prepare(title)
        self.points[0].payload['source_name'] = filename
        self.client.upsert(self.collection, self.points)
        with knowledge_scope(self.context(subject('RD-A'))):
            for mode in ('keyword', 'hybrid'):
                with self.subTest(mode=mode):
                    hits = self.catalog.search(filename, ['Wi-Fi'], mode=mode)
                    self.assertEqual([h['doc']['title'] for h in hits], [title])
            docs = self.catalog.documents(['Wi-Fi'])
            self.assertEqual([d['title'] for d in list_documents(docs, query=filename)['documents']], [title])

    def test_a_title_match_never_admits_a_foreign_department_source(self):
        title = 'Optical Alignment Guide.pdf'
        for point in self.points:
            point.payload['doc_name'] = title
            point.payload['content'] = 'Routine setup instructions.'
        self.client.upsert(self.collection, self.points)
        with knowledge_scope(self.context(subject('RD-A'))):
            hits = self.catalog.search(title, ['Wi-Fi'], mode='keyword')
            # Shared and own-department sources are legal; the other
            # department must stay absent even with an identical title.
            self.assertEqual({h['doc']['revision_id'] for h in hits},
                             {p.payload['document_id'] + ':v1' for p in self.points[:2]})


class FilenameAgentTests(unittest.TestCase):
    setUp = rag_fixtures.RagTests.setUp
    answer = rag_fixtures.RagTests.answer

    def test_original_question_identifier_accepts_the_actual_filename_alias(self):
        self.doc['title'] = 'Optical Alignment Reference'
        self.doc['original_file_name'] = '8X-R500.pdf'
        self.hit['chunk']['content'] = '接線前須關閉電源。'
        self.model.return_value = '接線前須關閉電源。[S1]'
        value = self.answer('請依《8X-R500.pdf》說明接線注意事項')
        self.model.assert_called()
        self.assertTrue(value['citations'])

    def test_a_different_original_filename_cannot_pass_the_question_guard(self):
        self.doc['title'] = 'Optical Alignment Reference'
        self.doc['original_file_name'] = '8X-R5000.pdf'
        self.hit['chunk']['content'] = '接線前須關閉電源。'
        value = self.answer('請依《8X-R500.pdf》說明接線注意事項')
        self.model.assert_not_called()
        self.assertEqual(value['citations'], [])


if __name__ == '__main__':
    unittest.main()
