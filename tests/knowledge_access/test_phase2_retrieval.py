"""In-memory Qdrant checks for ACL-first keyword/semantic/RRF retrieval."""
import unittest,uuid
from unittest.mock import Mock,patch
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct,VectorParams,Distance
from src.csit_access import ResourceRef
from src.knowledge_access import knowledge_scope,AccessDenied
from src.zone_pages.catalog import ZoneCatalog
from test_authority import policy,subject,fixture_context


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.refs=[ResourceRef(str(uuid.uuid4()),1,'TestReport') for _ in range(2)]
        policies={(ref.document_id,1,'TestReport'):policy(ref,owningDepartment='RD-A' if n==0 else 'RD-B') for n,ref in enumerate(self.refs)}
        self.context,self.authority=fixture_context(subject(),policies);self.addCleanup(self.authority.close)
        self.client=QdrantClient(':memory:');self.addCleanup(self.client.close)
        self.client.create_collection('phase2_fixture',vectors_config=VectorParams(size=2,distance=Distance.DOT))
        self.client.upsert('phase2_fixture',points=[PointStruct(id=str(uuid.uuid4()),vector=[1.0,0.0],payload={
            'source_type':'TestReport','document_id':ref.document_id,'document_version':1,'topic_zone':'產品驗證專區','doc_name':'Own' if n==0 else 'FOREIGN_SENTINEL',
            'content':'Widget DL throughput 120' if n==0 else 'Widget FOREIGN_SECRET_NUMBER 9999','model_numbers':['MODEL-A' if n==0 else 'FOREIGN_MODEL'],
            'index_state':'Active','chunk_index':0}) for n,ref in enumerate(self.refs)])
        self.encode=Mock(return_value=[[1.0,0.0]])
        self.catalog=ZoneCatalog(self.client,self.encode,sources=[('phase2_fixture',None,'content',())])

    def test_keyword_does_not_embed_and_foreign_source_is_excluded(self):
        self.encode.side_effect=AssertionError('keyword must not embed')
        with knowledge_scope(self.context):rows=self.catalog.search('Widget',['產品驗證專區'],mode='keyword')
        self.assertEqual(len(rows),1);self.assertNotIn('FOREIGN',str(rows));self.assertEqual(rows[0]['matched_by'],['fulltext'])
        self.encode.assert_not_called()

    def test_hybrid_uses_both_authorized_rankings_and_reciprocal_rank_fusion(self):
        with knowledge_scope(self.context):rows=self.catalog.search('Widget',['產品驗證專區'],mode='hybrid')
        self.assertEqual(rows[0]['matched_by'],['vector','fulltext']);self.assertAlmostEqual(rows[0]['score'],2/61)
        self.assertNotIn('9999',str(rows));self.encode.assert_called_once()

    def test_semantic_keeps_existing_result_contract_and_classification(self):
        with knowledge_scope(self.context):rows=self.catalog.search('Widget',['產品驗證專區'])
        self.assertEqual(rows[0]['matched_by'],['vector'])
        self.assertEqual(rows[0]['doc']['classification_values']['model'],['MODEL-A'])

    def test_authority_outage_is_not_reported_as_an_empty_catalogue(self):
        with patch.object(self.authority,'policy',side_effect=AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')):
            with knowledge_scope(self.context),self.assertRaises(AccessDenied):self.catalog.documents(['產品驗證專區'])
