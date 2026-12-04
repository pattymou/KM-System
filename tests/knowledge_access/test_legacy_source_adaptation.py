"""Legacy graph data must carry complete, authorized version provenance."""
import json
import unittest
import uuid
from dataclasses import asdict
from src.csit_access import ResourceRef, policy_hash
from src.knowledge_access import knowledge_scope, AccessDenied
from src.knowledge_sources import legacy_graph_results
from test_authority import fixture_context, policy, subject


class LegacySourceTests(unittest.TestCase):
    def setUp(self):
        self.ref=ResourceRef(str(uuid.uuid4()),1,'TestReport')
        self.other=ResourceRef(str(uuid.uuid4()),1,'TestReport')
        self.policies={(self.ref.document_id,1,'TestReport'):policy(self.ref)}
        self.context,client=fixture_context(subject(),self.policies);self.addCleanup(client.close)
        self.context.register('own','v1',self.ref)
        self.doc={'_source_key':'own','revision_id':'v1','_evidence_text':'Widget measured Throughput'}
        self.traversals=[];self.refs=None;self.names=('Widget','Throughput');owner=self
        class Graph:
            def query(self,query,params=None):
                if 'MATCH (d:Document)' in query:
                    return [{'document_id':'header-report','document_version':'V10','source_record_id':owner.ref.document_id+':v1'}]
                if 'RETURN doc.reference' in query:
                    owner.traversals.append(params)
                    return [{'reference':asdict(owner.ref),'entity':owner.names[0],'neighbor':owner.names[1],'relation':'HAS_RESULT'}]
                if 'AS references' in query:return [{'id':'community','references':owner.refs}] if owner.refs else []
                if 'c.summary AS summary' in query:
                    owner.traversals.append('summary');return [{'summary':'OWN_AGGREGATE'}]
                raise AssertionError(query)
        self.graph=Graph()

    def test_report_edge_retains_exact_source_without_shared_descriptions(self):
        with knowledge_scope(self.context):rows=legacy_graph_results(self.graph,'Widget',[self.doc])
        self.assertEqual(rows[0]['_source_reference'],asdict(self.ref))
        self.assertEqual(self.traversals[0]['documents'][0]['id'],'header-report')
        self.assertNotIn('description',str(rows))

    def test_existing_zone_graph_endpoint_reads_the_authorized_legacy_edges(self):
        import os
        from contextlib import nullcontext
        from types import SimpleNamespace
        from unittest.mock import patch
        with patch.dict(os.environ,{'KM_INSTANCE_ID':'da40'}):
            from src.web_api import zone_routes
        request=SimpleNamespace(state=SimpleNamespace(km_identity={'sub':'local'}))
        catalog=SimpleNamespace(documents=lambda _:[dict(self.doc)],chunks=lambda *a,**kw:([{'content':'Widget measured Throughput'}],1))
        with knowledge_scope(self.context),patch.object(zone_routes,'_catalog',return_value=catalog),patch.object(zone_routes,'_source_graph',return_value=nullcontext(self.graph)),patch('src.knowledge_sources.graph_results',return_value=[]):
            rows=zone_routes.zone_graph('csit',request,keyword='Widget')['results']
        self.assertEqual(rows[0]['entity'],'Widget')
        self.assertEqual(rows[0]['_source_reference']['document_id'],self.ref.document_id)

    def test_shared_node_values_absent_from_own_evidence_are_excluded(self):
        self.names=('FOREIGN_NODE_ATTRIBUTE','Throughput')
        with knowledge_scope(self.context):self.assertEqual(legacy_graph_results(self.graph,'Widget',[self.doc]),[])

    def test_community_requires_every_source_before_reading_summary(self):
        self.refs=json.dumps([asdict(self.ref),asdict(self.other)])
        with knowledge_scope(self.context):rows=legacy_graph_results(self.graph,'Widget',[self.doc])
        self.assertNotIn('summary',self.traversals)
        self.assertNotIn('OWN_AGGREGATE',str(rows))

    def test_provenanced_community_is_available_for_authorized_sources(self):
        self.refs=json.dumps([asdict(self.ref)])
        with knowledge_scope(self.context):rows=legacy_graph_results(self.graph,'Widget',[self.doc])
        self.assertIn('OWN_AGGREGATE',str(rows))
        self.assertIn('summary',self.traversals)

    def test_revoked_report_never_traverses(self):
        p=self.policies[self.ref.document_id,1,'TestReport'];p.update(isRevoked=True);p['policyHash']=policy_hash(p)
        with knowledge_scope(self.context),self.assertRaises(AccessDenied):legacy_graph_results(self.graph,'Widget',[self.doc])
        self.assertEqual(self.traversals,[])
