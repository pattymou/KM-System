"""Phase 2 read-only composition: synthetic authority, real API route contracts."""
import copy,json,os,unittest,uuid
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.csit_access import ResourceRef,policy_hash
from src.knowledge_access import AccessDenied,current_access,permits
from src.zone_pages.classification import project
from test_authority import policy,subject,fixture_context
with patch.dict(os.environ,{'KM_INSTANCE_ID':'da40'}):
    from src.web_api import knowledge_browse as browse, keeper_routes as keeper


class BrowseTests(unittest.TestCase):
    def setUp(self):
        self.refs=[ResourceRef(str(uuid.uuid4()),1,k) for k in ('TestReport','VendorFile','TestReport')]
        self.policies={(r.document_id,1,r.source_type):policy(r,owningDepartment='RD-B' if n==2 else 'RD-A') for n,r in enumerate(self.refs)}
        self.context,client=fixture_context(subject(),self.policies);self.addCleanup(client.close)
        self.rows=[]
        for i,ref in enumerate(self.refs):
            p={'model_numbers':['FOREIGN_SECRET_MODEL' if i==2 else 'MODEL-A' if i==0 else 'MODEL-B'],'keywords':['RF'],'test_items':['Throughput'],
               'classification':{'l1':'技術相關文件','l2':'Wi-Fi','l3':'射頻'}}
            self.context.register(str(i),'doc-'+str(i),ref)
            self.rows.append({'_source_key':str(i),'_collection':'fixture','_match':[],'revision_id':'doc-'+str(i),
                'title':'FOREIGN_SENTINEL' if i==2 else 'MODEL-A own' if i==0 else 'MODEL-B technical',
                'publisher':'CSIT','document_role':'測試報告' if i!=1 else '手冊','document_type':'TestReport' if i!=1 else 'Manual',
                'document_date':datetime.now(timezone.utc).date().isoformat(),'analysis_eligible':True,'version_label':'v1','summary':'Own summary',
                'topic_zone':'產品驗證專區' if i!=1 else 'WiFi 知識專區','source_type':ref.source_type,
                'classification_values':project(p,domain='產品驗證專區',source_group='csit_report' if i!=1 else 'csit_document',document_type='測試報告' if i!=1 else '手冊')})
        def documents(names):
            return [copy.deepcopy(d) for d in self.rows if permits(d['_source_key'],d['revision_id'])]
        self.searched=[]
        def search(query,names,top,history,**kwargs):
            docs=kwargs['documents'];self.searched.append(kwargs)
            for d in docs:current_access().require(d['_source_key'],d['revision_id'])
            return [{'doc':d,'score':1,'matched_by':['fulltext'] if kwargs['mode']=='keyword' else ['vector'],
                     'chunk':{'chunk_index':0,'location_label':'line1','content':'AUTHORIZED Widget Throughput'}} for d in docs]
        self.catalog=SimpleNamespace(documents=documents,search=search)
        self.addCleanup(patch.stopall)
        patch.object(browse,'source_context',return_value=self.context).start()
        patch.object(browse.csit,'_catalog',return_value=self.catalog).start()
        patch.object(browse.wifi,'_importer',return_value=SimpleNamespace()).start()
        patch.object(browse.wifi,'_documents',return_value=[{'revision_id':'wfa','title':'Public WiFi','publisher':'WFA','analysis_eligible':True,'topics':['MLO'],'document_role':'規格文件'},
           {'revision_id':'smuggled','title':'CSIT_RELABELED','source_system':'CSIT','analysis_eligible':True}]).start()
        patch.object(browse.wifi,'_wifi8_root',return_value=Path('/fixture')).start()
        patch.object(browse.wifi.digest_feed,'read_digest',return_value={'generated_at':'2026-12-04T00:00:00Z','items':[
            {'title':'RSS WiFi MLO','url':'https://news.example.test/article','source_name':'Public source','excerpt':'WiFi MLO source excerpt'},
            {'title':'PRIVATE_URL','url':'https://192.168.1.2/file','excerpt':'Never show'},
        ]}).start()
        self.model=patch.object(browse.csit,'_complete',side_effect=AssertionError('browse must not generate')).start()
        app=FastAPI();app.include_router(browse.router);app.include_router(keeper.router)
        @app.middleware('http')
        async def identity(request,call_next):
            request.state.km_identity={'sub':'local','instance_id':request.headers.get('x-test-instance','da40')}
            return await call_next(request)
        self.client=TestClient(app)

    def test_catalogue_counts_and_facets_exclude_foreign_and_relabelled_sources(self):
        r=self.client.get('/api/knowledge/catalog?zone=all');self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['total'],4)
        self.assertEqual([s['count'] for s in r.json()['overview']['sources']],[1,1,2])
        for forbidden in ['FOREIGN_SECRET_MODEL','FOREIGN_SENTINEL','CSIT_RELABELED','PRIVATE_URL']:
            self.assertNotIn(forbidden,r.text)
        self.assertEqual(r.headers['cache-control'],'private, no-store')
        self.model.assert_not_called()

    def test_same_source_in_two_existing_indexes_counts_once_but_both_are_searchable(self):
        duplicate=copy.deepcopy(self.rows[0]);duplicate['_source_key']='duplicate';duplicate['revision_id']='alias-record'
        self.context.register('duplicate','alias-record',self.refs[0]);self.rows.append(duplicate)
        r=self.client.get('/api/knowledge/catalog?source_group=csit_report')
        self.assertEqual(r.json()['total'],1)
        r=self.client.post('/api/knowledge/search',json={'query':'Widget','source_group':'csit_report','mode':'keyword'})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual({d['_source_key'] for d in self.searched[0]['documents']},{'0','duplicate'})
        self.assertEqual(len(r.json()['results']),1)

    def test_filters_are_metadata_driven_and_instance_name_is_current(self):
        r=self.client.get('/api/knowledge/catalog?zone=all&model=MODEL-A',headers={'x-test-instance':'test'})
        self.assertEqual(r.json()['instance_id'],'test');self.assertEqual(r.json()['total'],1)
        self.assertEqual(r.json()['documents'][0]['title'],'MODEL-A own')
        self.assertIn('WiFi 知識專區',r.json()['documents'][0]['classification_values']['domain'])
        self.assertEqual(len(r.json()['facets']),7)

    def test_missing_csit_binding_does_not_fake_a_successful_csit_query(self):
        with patch.object(browse,'source_context',side_effect=AccessDenied('KM_SOURCE_IDENTITY_BINDING_REQUIRED')):
            r=self.client.get('/api/knowledge/catalog?source_group=csit_report')
            self.assertEqual(r.status_code,403)
            r=self.client.get('/api/knowledge/catalog?source_group=external')
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()['total'],2)
            r=self.client.get('/api/knowledge/catalog')
            self.assertEqual(r.json()['source_status']['csit']['status'],'denied')
            self.assertNotIn('MODEL-A',r.text)

    def test_revoked_bound_identity_cannot_fall_back_to_external_sources(self):
        with patch.object(browse,'source_context',side_effect=AccessDenied('KM_SUBJECT_REVOKED')):
            r=self.client.get('/api/knowledge/catalog?source_group=external')
        self.assertEqual(r.status_code,403);self.assertNotIn('Public WiFi',r.text)

    def test_search_applies_selected_sources_and_classification_before_retrieval(self):
        r=self.client.post('/api/knowledge/search',json={'zone':'all','query':'Widget','mode':'keyword','filters':{'model':'MODEL-A'}})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual([d['_source_key'] for d in self.searched[0]['documents']],['0'])
        self.assertEqual(self.searched[0]['mode'],'keyword')
        self.assertEqual(r.json()['results'][0]['matched_by'],['fulltext'])
        self.assertNotIn('FOREIGN',r.text);self.model.assert_not_called()

    def test_external_results_are_bounded_to_current_package_and_news_are_labelled(self):
        engine=SimpleNamespace(search=Mock(return_value={'results':[{'revision_id':'wfa','source':'Public WiFi','content':'MLO','score':1,'matched_by':['fulltext']},
            {'revision_id':'smuggled','content':'CSIT_LEAK'}]}))
        with patch.object(browse,'_external_search_engine',return_value=engine):
            r=self.client.post('/api/knowledge/search',json={'zone':'wifi','source_group':'external','query':'MLO','mode':'keyword'})
        self.assertEqual(r.status_code,200,r.text);self.assertNotIn('CSIT_LEAK',r.text)
        self.assertEqual(engine.search.call_args.args[1].revision_ids,('wfa',))
        self.assertEqual(engine.search.call_args.args[1].mode,'keyword')
        self.assertTrue(any(x['source_kind']=='daily_digest' and x['matched_by']==['fulltext'] for x in r.json()['results']))

    def test_graph_mode_retains_its_authorized_document_reference_without_generation(self):
        from contextlib import nullcontext
        queries=[]
        owner=self
        class Graph:
            def query(inner,statement,params=None):
                queries.append((statement,params))
                if params is None:
                    if 'n.sourceVersion AS source' in statement:return [{'source':'own','lineage':json.dumps({'sourceSystem':'CSIT','documentId':owner.refs[0].document_id,'version':1})}]
                    return []
                return [{'source_version':'own','entity':'Widget','type':'DUT','connections':[{'neighbor':'Throughput','relation':'TESTED_BY'}]}]
        with patch.object(browse.csit,'_source_graph',return_value=nullcontext(Graph())):
            r=self.client.post('/api/knowledge/search',json={'zone':'all','source_group':'csit_report','query':'Widget','mode':'graph'})
        self.assertEqual(r.status_code,200,r.text)
        graph=[row for row in r.json()['results'] if row['matched_by']==['graph']]
        self.assertEqual(graph[0]['revision_id'],'doc-0')
        self.assertIn('Throughput',graph[0]['content']);self.assertNotIn('FOREIGN',r.text)
        self.model.assert_not_called()

    def test_model_and_unknown_source_filters_do_not_expand_scope(self):
        self.assertEqual(self.client.get('/api/knowledge/catalog?source_group=made-up').status_code,422)
        self.assertEqual(self.client.get('/api/knowledge/catalog?zone=unknown').status_code,404)
        self.assertEqual(self.client.post('/api/knowledge/search',json={'query':'x','filters':{'owner_department':'RD-B'}}).status_code,422)

    def test_revocation_before_response_suppresses_metadata_and_statistics(self):
        def revoke(*args):
            p=self.policies[self.refs[0].document_id,1,'TestReport'];p['isRevoked']=True;p['policyHash']=policy_hash(p)
            return [],{'status':'ok'}
        with patch.object(browse,'_external_documents',side_effect=revoke):r=self.client.get('/api/knowledge/catalog')
        self.assertEqual(r.status_code,403,r.text);self.assertNotIn('MODEL-A own',r.text)

    def test_keeper_uses_authorized_metadata_instead_of_raw_graph_or_sql_counts(self):
        registry=SimpleNamespace(complete_for=lambda *a,**kw:(None,SimpleNamespace(id='default',label='default')))
        captured=[]
        def route(question,complete,zones,stats,entity_zones):
            captured.append((stats,entity_zones('MODEL-A')));return {'answer':'safe'}
        with patch('src.web_api.llm_profiles.get_registry',return_value=registry),patch.object(keeper,'_llm_complete',return_value=None),patch.object(keeper,'_zones',return_value=[]),patch.object(keeper.routing,'route',side_effect=route):
            r=self.client.post('/api/keeper/route',json={'question':'MODEL-A','stats':{'csit':{'week':999999}}})
        self.assertEqual(r.status_code,200,r.text)
        self.assertNotIn('999999',str(captured));self.assertEqual(captured[0][1],[{'id':'csit','count':1}])
        self.model.assert_not_called()
