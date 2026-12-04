"""Unauthorized raw payloads are excluded before retrieval and vector queries."""
import unittest,uuid
from types import SimpleNamespace
from src.csit_access import ResourceRef
from src.knowledge_access import knowledge_scope
from src.zone_pages.catalog import ZoneCatalog
from test_authority import policy,subject,fixture_context


class CatalogSourceTests(unittest.TestCase):
    def test_metadata_only_inventory_and_authorized_query_with_existing_filters(self):
        own=ResourceRef(str(uuid.uuid4()),1,'VendorFile',str(uuid.uuid4()))
        foreign=ResourceRef(str(uuid.uuid4()),1,'VendorFile',str(uuid.uuid4()))
        policies={(r.document_id,1,r.source_type):policy(r,owningDepartment=d) for r,d in [(own,'RD-A'),(foreign,'RD-B')]}
        context,client=fixture_context(subject(),policies);self.addCleanup(client.close)
        retrieved=[];queries=[]
        points={r.document_id:SimpleNamespace(id=r.document_id,score=1,payload={'document_id':r.document_id,'document_version':1,'source_type':r.source_type,
            'source_entity_id':r.source_entity_id,'topic_zone':'Zone','doc_name':label,'content':content}) for r,label,content in [(own,'Own','OWN CONTENT'),(foreign,'Foreign','FOREIGN SENTINEL')]}
        class Qdrant:
            def scroll(self,collection,**kw):
                self_fields=kw['with_payload']
                assert isinstance(self_fields,list) and 'content' not in self_fields and 'summary' not in self_fields
                return [SimpleNamespace(id=p.id,payload={k:v for k,v in p.payload.items() if k in self_fields}) for p in points.values()],None
            def retrieve(self,collection,ids,**kw):
                retrieved.extend(ids);return [points[i] for i in ids]
            def query_points(self,collection,**kw):
                queries.append(kw['query_filter'].model_dump())
                # Check actual nested ACL predicates before returning a hit.
                import json
                self_filter=json.dumps(queries[-1]);assert own.document_id in self_filter and foreign.document_id not in self_filter
                assert 'project_id' in self_filter and 'fixture-project' in self_filter
                return SimpleNamespace(points=[points[own.document_id]])
        catalog=ZoneCatalog(Qdrant(),lambda _: [[1,0]],sources=[('fixture',None,'content',())])
        with knowledge_scope(context):hits=catalog.search('query',['Zone'],filters={'project_id':'fixture-project'})
        self.assertEqual(retrieved,[own.document_id])
        self.assertEqual(hits[0]['chunk']['content'],'OWN CONTENT')
        self.assertNotIn('FOREIGN',str(hits))
