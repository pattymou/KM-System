"""Phase 5 business boundaries; all inputs are explicit synthetic fixtures."""
import copy
import os
import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.report_numeric import compare, engineering, rca, rca_service
from src.knowledge_access import AccessContext, AccessDenied, knowledge_scope
from src.web_api.knowledge_boundary import source_authorization
from src.web_api import rca_routes, knowledge_browse
from test_authority import subject


def run(rid='A', value=100, **kw):
    result={'test_run_id':rid,'document_id':rid,'csit_id':'source-'+rid,'source_record_id':'source-'+rid+':v2',
        'document_version':'2','product_id':'product-1','dut_model':'Model-1','report_type':'labeled_pdf',
        'firmware_version':'v1','hardware_version':'h1','test_date':'2026-01-01','overall_result':'Pass',
        'quality_status':'clean','formula_error_count':0,'error_summary':[],
        'conditions':[{'name':'temperature','value':25,'text_value':None,'unit':'C','band':None,'bandwidth_mhz':None}],
        'criteria':[{'criteria_value':80,'criteria_unit':'Mbps'}],
        'results':[], 'measurements':[{'test_case_id':'speed','test_case_name':'Speed','metric_name':'throughput',
            'unit':'Mbps','value_basis':'measured','value':value,'source_sheet':'Sheet1','source_cell_range':'A1'}]}
    result.update(kw)
    for c in result['criteria']:
        for key in engineering.CRITERIA:c.setdefault(key,None)
    return result


class ComparisonTests(unittest.TestCase):
    def pack(self,a=None,b=None,**kwargs):return compare.compare_runs([a or run(),b or run('B',130)],{'throughput':True},**kwargs)
    def test_matching_explicit_basis_allows_direction(self):
        p=self.pack();self.assertTrue(p['comparability']['comparable']);self.assertEqual(p['diffs'][0]['worst_assessment'],'improvement')
    def test_changed_conditions_cannot_rank(self):
        b=run('B',130);b['conditions'][0]['value']=40;p=self.pack(b=b)
        self.assertFalse(p['comparability']['comparable']);self.assertEqual(p['diffs'][0]['worst_assessment'],'changed');self.assertIsNone(p['findings'])
    def test_unknown_conditions_cannot_rank(self):self.assertFalse(self.pack(b=run('B',130,conditions=[]))['comparability']['comparable'])
    def test_changed_criteria_cannot_rank(self):self.assertFalse(self.pack(b=run('B',130,criteria=[{'criteria_value':120,'criteria_unit':'Mbps'}]))['comparability']['comparable'])
    def test_unknown_version_cannot_rank(self):self.assertFalse(self.pack(b=run('B',130,firmware_version=None,hardware_version=None))['comparability']['comparable'])
    def test_units_never_align_or_enter_same_noise_group(self):
        b=run('B',130);b['measurements'][0]['unit']='Gbps';p=self.pack(b=b)
        self.assertFalse(p['comparability']['comparable']);self.assertFalse(p['diffs']);self.assertEqual(p['coverage'][0]['unit_mismatch'],['Gbps','Mbps'])
    def test_duplicate_measurements_do_not_rank(self):
        b=run('B',130);b['measurements']*=2;self.assertFalse(self.pack(b=b)['comparability']['comparable'])
    def test_definition_mismatch_does_not_rank(self):
        b=run('B',130);b['measurements'][0]['test_case_name']='Different experiment';self.assertFalse(self.pack(b=b)['comparability']['comparable'])
    def test_other_version_history_not_used_for_noise(self):
        history=[run('H'+str(i),v,firmware_version='v9') for i,v in enumerate([90,110,95,105,88,112])]
        self.assertFalse(self.pack(history=history)['noise']['applied'])
    def test_same_setup_history_still_applies(self):
        history=[run('H'+str(i),v) for i,v in enumerate([90,110,95,105,88,112])]
        self.assertTrue(self.pack(history=history)['noise']['applied'])
    def test_unknown_direction_not_invented(self):
        p=compare.compare_runs([run(),run('B',130)],{});self.assertEqual(p['diffs'][0]['worst_assessment'],'changed')


class DossierTests(unittest.TestCase):
    def test_similar_names_do_not_merge_product_ids(self):
        d=engineering.dossier([run(),run('B',130,product_id='product-2')]);self.assertEqual(len(d['trends']),2)
    def test_versions_are_separate_trend_groups(self):
        d=engineering.dossier([run(),run('B',130,firmware_version='v2')]);self.assertEqual(len(d['trends']),2)
    def test_missing_date_not_filled_from_ingestion(self):
        d=engineering.dossier([run(test_date=None),run('B',130)]);g=d['trends'][0];self.assertEqual(g['undated_samples'],1);self.assertIsNone(g['trend'])
    def test_dated_trend_and_outlier_keep_original_sources(self):
        d=engineering.dossier([run(str(i),v,test_date=f'2026-01-0{i+1}') for i,v in enumerate([100,101,100,102,200])],{'throughput':True})
        g=d['trends'][0];self.assertEqual(g['trend']['delta'],100);self.assertTrue(g['points'][-1]['outlier']);self.assertEqual(g['points'][-1]['source_reference']['document_id'],'source-4')
    def test_unknown_conditions_no_trend_assessment(self):
        g=engineering.dossier([run(conditions=[]),run('B',130,conditions=[],test_date='2026-02-01')])['trends'][0];self.assertIsNone(g['trend'])
    def test_failed_item_strategy_is_grounded(self):
        r=run(results=[{'result':'Fail','item_label':'RX sensitivity'}]);item=engineering.strategy([r])[0]
        self.assertEqual(item['run_ids'],['A']);self.assertIn('RX sensitivity',item['basis'])
    def test_no_claimed_confirmed_root_cause(self):self.assertEqual(engineering.dossier([run()])['confirmed_root_causes'],[])
    def test_service_passes_text_evidence_and_uses_existing_comparison(self):
        @contextmanager
        def conn():yield Mock()
        pack=compare.compare_runs([run(),run('B',130)])
        with patch.object(compare,'build_pack',return_value=pack),patch.object(rca,'run_rca',return_value={'status':'ok'}) as model:
            value=rca_service.analyze(conn,[],Mock(),['A','B'],knowledge=lambda p,q:{'texts':{'T1':{'text':'原文處理方法'}},'cases':[]})
        self.assertEqual(model.call_args.kwargs['texts']['T1']['text'],'原文處理方法');self.assertIn('validation_strategy',value)
    def test_source_denial_never_reaches_model(self):
        @contextmanager
        def conn():yield Mock()
        model=Mock()
        with patch.object(compare,'build_pack',side_effect=AccessDenied('revoked')),self.assertRaises(AccessDenied):
            rca_service.analyze(conn,[],model,['A','B'])
        model.assert_not_called()
    def test_checker_rejects_confirmed_root_assertion(self):
        pack={'evidence':{'D1':{'kind':'measurement','value':100}},'directions_defined':['throughput']}
        analysis={'summary':'已確認根因為韌體','observations':[{'text':'觀察','evidence':['D1']}],'hypotheses':[],'unexplained':[],'data_gaps':[]}
        self.assertFalse(rca.verify(analysis,pack)['ok'])


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.context=AccessContext(subject(),lambda _:True,lambda *_:None)
        @contextmanager
        def connect():yield Mock()
        async def authority(request: __import__('starlette.requests',fromlist=['HTTPConnection']).HTTPConnection):
            request.state.km_identity={'sub':'fixture','instance_id':'da40'}
            with knowledge_scope(self.context):yield
        app=FastAPI();app.dependency_overrides[source_authorization]=authority
        app.include_router(rca_routes.create_router(connect=connect,tasks=Mock()))
        self.client=TestClient(app);self.addCleanup(self.client.close)
    def test_one_report_uses_no_model_and_no_store_mutation(self):
        with patch.object(compare,'load_runs',return_value=[run()]),patch.object(compare,'load_directions',return_value={}),patch.object(knowledge_browse,'engineering_knowledge',return_value={'cases':[],'texts':{}}):
            r=self.client.post('/api/rca/v1/engineering',json={'run_ids':['A']})
        self.assertEqual(r.status_code,200);self.assertIn('no-store',r.headers['cache-control']);self.assertEqual(r.json()['reports'][0]['product_id'],'product-1')
    def test_reuses_existing_authorized_aggregate_only_with_explicit_apparatus_id(self):
        from src.web_api import zone_routes
        record=run();record['conditions'].append({'name':'apparatus_id','text_value':'equipment-a'})
        with patch.object(compare,'load_runs',return_value=[record]),patch.object(compare,'load_directions',return_value={}),patch.object(knowledge_browse,'engineering_knowledge',return_value={'cases':[],'texts':{}}),patch.object(zone_routes,'zone_equipment_analyses',return_value={'analyses':[]}) as existing:
            r=self.client.post('/api/rca/v1/engineering',json={'run_ids':['A']})
        self.assertEqual(r.status_code,200);self.assertEqual(existing.call_args.args[:2],('csit','equipment-a'))
        self.assertEqual(r.json()['equipment_aggregates'][0]['apparatus_id'],'equipment-a')

    def test_history_exact_id_bound_not_ilike(self):
        with patch.object(compare,'_rows',return_value=[]) as rows:
            r=self.client.get('/api/rca/v1/engineering?product_id=Model%25')
        self.assertEqual(r.status_code,200);self.assertEqual(rows.call_args.args[2]['product'],'Model%');self.assertNotIn('ILIKE',rows.call_args.args[1]);self.assertEqual(r.json()['reports'],[])
    def test_ambiguous_identity_rejected(self):self.assertEqual(self.client.get('/api/rca/v1/engineering?product_id=A&apparatus_id=B').status_code,422)
    def test_over_six_selected_rejected_before_reads(self):
        with patch.object(compare,'load_runs') as load:r=self.client.post('/api/rca/v1/engineering',json={'run_ids':list('ABCDEFG')})
        self.assertEqual(r.status_code,422);load.assert_not_called()
    def test_missing_or_denied_run_cannot_partially_compare(self):
        with patch.object(compare,'load_runs',side_effect=compare.CompareError('not found')),patch.object(knowledge_browse,'engineering_knowledge') as knowledge:
            r=self.client.post('/api/rca/v1/engineering',json={'run_ids':['denied']})
        self.assertEqual(r.status_code,422);knowledge.assert_not_called()


class IdentityAndScopeTests(unittest.TestCase):
    def test_physical_equipment_ids_keep_history_separate(self):
        a,b=run(),run('B',130)
        for r,eid in [(a,'equipment-a'),(b,'equipment-b')]:
            r['conditions'].append({'name':'apparatus_id','text_value':eid})
        self.assertEqual(len(engineering.dossier([a,b])['trends']),2)
        self.assertTrue(engineering.comparability([a,b])['comparable'])
    def test_numeric_tool_never_resolves_by_substring(self):
        from src.report_numeric import query
        with patch.object(query,'_rows',return_value=[]) as rows:
            with self.assertRaises(query.QueryError):query._product_ids(Mock(),['partial-name'],[])
        self.assertEqual(rows.call_count,1);self.assertNotIn('ILIKE',rows.call_args.args[1])
    def test_unavailable_model_preserves_computed_evidence(self):
        @contextmanager
        def conn():yield Mock()
        pack=compare.compare_runs([run(),run('B',130)])
        with patch.object(compare,'build_pack',return_value=pack):
            value=rca_service.analyze(conn,[],Mock(side_effect=TimeoutError()),['A','B'])
        self.assertEqual(value['rca']['status'],'unavailable');self.assertEqual(value['pack'],pack)
    def test_model_revocation_does_not_become_model_unavailable(self):
        @contextmanager
        def conn():yield Mock()
        pack=compare.compare_runs([run(),run('B',130)])
        with patch.object(compare,'build_pack',return_value=pack),self.assertRaises(AccessDenied):
            rca_service.analyze(conn,[],Mock(side_effect=AccessDenied('revoked')),['A','B'])
    def test_related_cases_use_exact_metadata_or_label_topic_candidate(self):
        context=AccessContext(subject(),lambda _:True,lambda *_:None)
        docs=[{'revision_id':'exact','title':'Exact source','source_group':'csit_document','classification_values':{'model':['Model-1']},'source_kind':'csit'},
              {'revision_id':'similar','title':'Model-10','source_group':'csit_document','classification_values':{'model':['Model-10']},'source_kind':'csit'}]
        analysis={'observations':[{'kind':'solution','evidence':{'quote':'original solution','location':{}}}],'relations':[],'coverage':{}}
        with knowledge_scope(context),patch.object(knowledge_browse,'_csit_documents',return_value=docs),patch.object(knowledge_browse,'_external_documents',return_value=([],{'status':'ok'})),patch.object(knowledge_browse,'_understanding',return_value=analysis):
            value=knowledge_browse.engineering_knowledge([run()])
        self.assertEqual(len(value['cases']),1);self.assertEqual(value['cases'][0]['document']['revision_id'],'exact')
        self.assertEqual(value['texts']['T1']['text'],'original solution')


class NumericEvidenceTests(unittest.TestCase):
    def test_question_numbers_do_not_become_database_facts(self):
        pack={'evidence':{'D1':{'kind':'measurement','value':100}},'directions_defined':['throughput']}
        a={'summary':'量測為 9876 Mbps','observations':[{'text':'量測為 9876 Mbps','evidence':['D1']}],'hypotheses':[],'unexplained':[],'data_gaps':[]}
        self.assertFalse(rca.verify(a,pack,question='是不是 9876 Mbps')['ok'])

class EvidenceBoundTests(unittest.TestCase):
    def test_oversized_report_is_rejected_not_silently_truncated(self):
        from datetime import date
        record=run(test_date=date(2026,1,1))
        def rows(conn,sql,params):
            if 'SELECT test_run_id, product_id' in sql:return [record]
            if 'FROM km_test.test_measurement' in sql:
                self.assertIn('LIMIT 5001',sql);return [{'value':1}]*5001
            return []
        with patch.object(compare,'_rows',side_effect=rows),self.assertRaises(compare.CompareError):
            compare.load_runs(Mock(),['A'],minimum=1)
