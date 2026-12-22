"""Document-name retrieval using synthetic titles and the existing source fence."""
import unittest

from src.knowledge_access import knowledge_scope
from src.zone_pages.relevance import relevance
from test_authority import subject
import test_core_engine as core_fixtures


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


if __name__ == '__main__':
    unittest.main()
