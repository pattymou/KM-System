"""The existing extraction metadata supplies facets; no model re-extraction."""
import unittest,uuid
from types import SimpleNamespace
from src.csit_integration_v1.doclib_metadata import classification_payload
from src.csit_integration_v1.doclib_pipeline import DocLibQdrantWriter
from src.csit_integration_v1.v2_pipeline import V2QdrantWriter
from src.zone_pages.classification import project


class MetadataTests(unittest.TestCase):
    def test_classification_retains_source_evidence_and_drops_invented_model_names(self):
        text='MODEL-A supports 802.11 Throughput. Source manual.'
        value=classification_payload({'documentType':'Manual','title':'Source manual','modelNumbers':['MODEL-A','INVENTED-X'],'technologies':['802.11'],'testItems':['Throughput']},text)
        self.assertEqual(value['technical']['modelNumbers'],['MODEL-A'])
        self.assertNotIn('INVENTED-X',str(value))
        labels=project(value,domain='WiFi 知識專區',source_group='csit_document',document_type='手冊')
        self.assertEqual(labels['model'],['MODEL-A']);self.assertIn('Throughput',labels['test_item'])

    def test_explicit_metadata_clear_does_not_revive_older_semantic_model_tags(self):
        value=project({'model_numbers':[],'technical':{'modelNumbers':['OLD-TAG']}},domain='WiFi',source_group='csit_document')
        self.assertEqual(value['model'],[])

    def test_existing_writers_index_the_same_validated_metadata_and_keep_source_identity(self):
        stored=[]
        client=SimpleNamespace(delete=lambda *a,**k:None,upsert=lambda collection_name,points,wait:stored.extend(points))
        did=str(uuid.uuid4());text='MODEL-A supports Throughput.'
        semantic={'documentType':'Manual','modelNumbers':['MODEL-A'],'testItems':['Throughput']}
        v1={'document_file_id':did,'request_payload':{'classification':{}},'expected_sha256':'a'*64,
            'csit_job_id':str(uuid.uuid4()),'original_file_name':'source.txt'}
        DocLibQdrantWriter(client,'fixture',lambda texts:[[1.0,0.0] for _ in texts],500).write(text,v1,semantic)
        p=stored[-1].payload;self.assertEqual(p['source_type'],'DocumentLibraryFile');self.assertEqual(p['technical']['modelNumbers'],['MODEL-A'])
        self.assertEqual(p['document_file_id'],did)
        v2={**v1,'source_type':'VendorFile','source_entity_id':did,'document_id':did,'version':1,'event_id':str(uuid.uuid4())}
        V2QdrantWriter(client,'fixture',lambda texts:[[1.0,0.0] for _ in texts],500).write(text,v2,{'model_numbers':[]},semantic)
        p=stored[-1].payload;self.assertEqual(p['document_id'],did);self.assertEqual(p['model_numbers'],[])
        self.assertEqual(project(p,domain='設備',source_group='csit_document')['model'],[])
