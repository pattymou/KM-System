"""New read-only analysis API; legal source context exercised before any text reads."""
import unittest
from unittest.mock import patch
from test_phase2_browse import BrowseTests
from src.web_api import knowledge_browse as browse
from src.knowledge_access import current_access
from src.csit_access import policy_hash

class AnalysisTests(unittest.TestCase):
    setUp=BrowseTests.setUp
    def chunks(self,doc,count,bounded=False):
        self.assertTrue(bounded);self.assertEqual(count,80)
        current_access().require(doc['_source_key'],doc['revision_id'])
        self.reads.append(doc['revision_id'])
        return [{'content':'# RF\nModel: MODEL-A\nCondition: 25 C\nThroughput: 100 Mbps\n','chunk_index':0}],1
    def post(self,*ids):
        return self.client.post('/api/knowledge/analysis',json={'documents':[{'revision_id':i,'source_kind':'csit'} for i in ids]})
    def test_positive_compare_uses_current_acl_and_no_generation(self):
        self.reads=[];self.catalog.chunks=self.chunks
        r=self.post('doc-0','doc-1');self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.reads,['doc-0','doc-1']);self.assertFalse(r.json()['generation_used'])
        self.assertEqual(r.headers['cache-control'],'private, no-store')
        self.assertTrue(r.json()['comparison']['measurement_comparisons'])
        self.assertNotIn('FOREIGN',r.text);self.model.assert_not_called()
    def test_inaccessible_selection_rejects_entire_request_before_reading(self):
        self.reads=[];self.catalog.chunks=self.chunks
        r=self.post('doc-0','doc-2');self.assertEqual(r.status_code,404,r.text)
        self.assertEqual(self.reads,[]);self.assertNotIn('Own summary',r.text)
    def test_revocation_during_read_invalidates_whole_result(self):
        self.reads=[]
        def chunks(doc,count,bounded=False):
            result=self.chunks(doc,count,bounded)
            p=self.policies[(self.refs[0].document_id,1,self.refs[0].source_type)];p['isRevoked']=True;p['policyHash']=policy_hash(p)
            return result
        self.catalog.chunks=chunks
        r=self.post('doc-0');self.assertEqual(r.status_code,403,r.text)
        self.assertNotIn('Throughput',r.text)
    def test_external_original_excerpt_not_generated_summary_and_precise_page_reused(self):
        doc={'source_kind':'daily_digest','title':'802.11ax','summary':'INVENTED SUMMARY','_analysis_text':'802.11ax\nOriginal excerpt'}
        a=browse._understanding(doc)
        self.assertNotIn('INVENTED',str(a));self.assertEqual(a['coverage']['input_scope'],'headline_excerpt')
        quote='Throughput: 100 Mbps'
        with patch.object(browse,'_analysis_chunks',return_value=([{'content':quote,'document_intelligence':{'chunk_start':0,'observations':[{'evidence':{'quote':quote,'location':{'kind':'pdf_page','page':4}}}]}}],1)):
            a=browse._understanding({'source_kind':'csit'})
        self.assertEqual(a['observations'][0]['evidence']['location']['page'],4)
    def test_limit_and_unknown_version_are_explicit_failures(self):
        self.assertEqual(self.post(*['doc-0']*7).status_code,422)
        self.assertEqual(self.post('superseded').status_code,404)
