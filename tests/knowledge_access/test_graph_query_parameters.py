"""原深層／混合檢索不可把關鍵字當Cypher執行；無Neo4j／LLM外連。"""
import unittest
from unittest.mock import Mock
from src.search import SearchEngine


class GraphQueryParameterTests(unittest.TestCase):
    def engine(self, keywords, rows=None):
        calls=[]
        class Session:
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def run(self,statement,**params):
                calls.append((statement,params));return rows or []
        class Driver:
            def session(self,**options):
                calls.append(('session',options));return Session()
        engine=SearchEngine.__new__(SearchEngine)
        engine.default_deep_top_k=6
        engine.classify_intent=lambda _:('search',1.0)
        engine.extract_keywords=lambda _:keywords
        engine.expand_synonyms=lambda k:k
        engine.get_entity_types_for_intent=lambda _:['DUT\' OR true //']
        engine._get_neo4j_driver=lambda:Driver()
        engine.filter_by_similarity=lambda rows,**_:rows
        return engine,calls

    def check(self,method,mode):
        malicious="device' MATCH (n) DETACH DELETE n //"
        engine,calls=self.engine([malicious,'O\'Reilly'])
        value=getattr(engine,method)('query',mode=mode,top_k=4)
        self.assertEqual(value['status'],'success')
        statement,params=calls[-1]
        self.assertNotIn(malicious,statement)
        self.assertNotIn("O'Reilly",statement)
        self.assertEqual(params['keywords'],[malicious,"O'Reilly"])
        self.assertEqual(params['limit'],4)
        self.assertEqual(calls[0],('session',{'default_access_mode':'READ'}))
        if mode=='local':
            self.assertEqual(params['types'],["DUT' OR true //"])
            self.assertNotIn("DUT' OR true",statement)

    def test_deep_search_local_and_global_bind_values(self):
        for mode in ['local','global']:
            with self.subTest(mode=mode):self.check('deep_search',mode)

    def test_hybrid_raw_graph_local_and_global_bind_values(self):
        for mode in ['local','global']:
            with self.subTest(mode=mode):self.check('_deep_search_raw',mode)

    def test_empty_keywords_are_a_valid_empty_selection(self):
        engine,calls=self.engine([])
        result=engine._deep_search_raw('query')
        self.assertEqual(result['status'],'success')
        self.assertEqual(calls[-1][1]['keywords'],[])
        self.assertIn('any(keyword IN $keywords',calls[-1][0])

    def test_existing_hits_and_answer_generation_are_preserved(self):
        row={'entity':'device','type':'DUT','description':'source text','connections':[],
             'name':'original document','content':'source text'}
        for method in ['deep_search','_deep_search_raw']:
            for mode in ['local','global']:
                with self.subTest(method=method,mode=mode):
                    engine,calls=self.engine(['device'],[row])
                    engine._format_graph_context=lambda _: 'source text'
                    engine._generate_answer_with_graph=Mock(return_value='original answer')
                    result=getattr(engine,method)('query',mode=mode)
                    self.assertEqual(result['status'],'success')
                    if method=='deep_search':
                        self.assertEqual(result['answer'],'original answer')
                        engine._generate_answer_with_graph.assert_called_once()
                    else:
                        self.assertEqual(len(result['graph_results']),1)
                        engine._generate_answer_with_graph.assert_not_called()
