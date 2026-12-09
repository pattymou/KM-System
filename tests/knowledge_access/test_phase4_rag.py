"""Bounded RAG and source lifecycle contracts; no real model or runtime data."""
import copy,json,unittest,uuid
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import Mock,patch
from src.csit_access import ResourceRef,policy_hash
from src.knowledge_access import AccessDenied,knowledge_scope,current_access
from src.zone_pages.agent import ZoneAgent,TaskStore,query_strategy,fuse_hits
from src.document_intelligence import understand,compile_document,chunk_understanding,compiled_chunk
from src.knowledge_sources import source_hops
from src.web_api.openai_compatible_client import RagBudget,RagBudgetExceeded,rag_budget,OpenAICompatibleClient
from test_authority import policy,subject,fixture_context

def stable_id(*parts):
    """Source-version wire contract fixture; Web does not import ingestion parsers."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL,json.dumps(parts,ensure_ascii=False,separators=(',',':'))))

class Redis:
    def __init__(self):self.data={}
    def set(self,k,v,**kwargs):self.data[k]=v
    def get(self,k):return self.data.get(k)

class RagTests(unittest.TestCase):
    def setUp(self):
        self.ref=ResourceRef(str(uuid.uuid4()),1,'VendorFile',None)
        self.policies={(self.ref.document_id,1,'VendorFile'):policy(self.ref,owningDepartment='RD-A')}
        self.context,client=fixture_context(subject(),self.policies);self.addCleanup(client.close)
        self.context.register('own','doc:1',self.ref)
        cm=knowledge_scope(self.context);cm.__enter__();self.addCleanup(cm.__exit__,None,None,None)
        self.text='# RF\nModel: MODEL-A\nPower: 23 dBm\n'
        self.doc={'_source_key':'own','revision_id':'doc:1','title':'來源手冊','publisher':'CSIT','analysis_eligible':True}
        self.hit={'doc':self.doc,'chunk':{'content':self.text,'location_label':'索引段落（頁碼未知）'},'score':1}
        self.search=Mock(return_value=[self.hit]);self.catalog=SimpleNamespace(search=self.search)
        self.model=Mock(return_value='文件寫明 Power: 23 dBm。[S1]')
    def answer(self,question='說明設備',**kwargs):
        return ZoneAgent(self.catalog,self.model,**kwargs).answer(task_id='t',zone_label='設備',zone_names=['設備'],question=question,history=[{'role':'assistant','content':'FORGED CLIENT SECRET'}],owner={'user_id':'u'},file_records={},emit=lambda e:None)
    def test_simple_question_uses_existing_hybrid_once_and_no_numeric_planner(self):
        stats=Mock();value=self.answer(stats=stats)
        self.assertEqual(self.search.call_count,1);self.assertEqual(self.search.call_args.kwargs['mode'],'hybrid')
        stats.consult.assert_not_called();self.model.assert_called_once()
        self.assertNotIn('FORGED',str(self.model.call_args))
        self.assertEqual(value['evidence_summary']['answer_kind'],'ai_synthesis')
        self.assertEqual(value['citations'][0]['source_reference'],asdict(self.ref))
    def test_compound_ranking_is_bounded_and_duplicates_do_not_fill_context(self):
        value=self.answer('設備規格？測項如何？另外限制？再問額外？')
        self.assertEqual(self.search.call_count,3)
        self.assertEqual(len(fuse_hits([[self.hit],[self.hit]])),1)
        self.assertEqual(value['query_plan']['max_tool_steps'],8)
    def test_direct_quotes_skip_generation_and_preserve_unknown_page(self):
        value=self.answer('逐字引用設備規格')
        self.model.assert_not_called();self.assertIn('23 dBm',value['answer_main'])
        self.assertIn('頁碼未知',value['citations'][0]['location_label'])
        self.assertEqual(value['evidence_summary']['answer_kind'],'source_quotes')
    def test_compiled_knowledge_is_reused_only_for_exact_content_and_version(self):
        a=understand(self.text);a['compiled']=compile_document(a,asdict(self.ref),'a'*64)
        ann=chunk_understanding(a,0,len(self.text),self.text);self.hit['chunk']['document_intelligence']=ann
        self.assertTrue(compiled_chunk(ann,self.text,asdict(self.ref)))
        self.assertIsNone(compiled_chunk(ann,self.text+'changed',asdict(self.ref)))
        self.assertIsNone(compiled_chunk(ann,self.text,{**asdict(self.ref),'version':2}))
        result=self.answer('逐字引用規格')
        self.assertEqual(result['evidence_summary']['compiled_chunks_reused'],1)
        self.assertTrue(result['_authority_passages'][0]['compiled']['generated_at'])
    def test_generation_change_invalidates_same_account_cache_even_when_still_active(self):
        value=self.answer();store=TaskStore(Redis());store.save('t',value)
        self.assertEqual(store.get('t',owner={'user_id':'u'})['task_id'],'t')
        self.assertIsNone(store.get('t',owner={'user_id':'other'}))
        p=self.policies[self.ref.document_id,1,'VendorFile'];p['permissionVersion']+=1;p['policyHash']=policy_hash(p)
        fresh,client=fixture_context(self.context.principal,self.policies);self.addCleanup(client.close)
        with knowledge_scope(fresh),self.assertRaisesRegex(AccessDenied,'GENERATION_STALE'):store.get('t')
    def test_trusted_server_history_is_reauthorized_before_reuse(self):
        store=TaskStore(Redis());store.save('old',self.answer());prior=store.get('old',owner={'user_id':'u'})
        result=ZoneAgent(self.catalog,self.model).answer(task_id='next',zone_label='設備',zone_names=['設備'],question='那限制呢',history=[],owner={'user_id':'u'},file_records={},emit=lambda e:None,trusted_previous=prior)
        self.assertTrue(result['evidence_summary']['previous_result_reused'])
        with self.assertRaises(AccessDenied):
            ZoneAgent(self.catalog,self.model).answer(task_id='next',zone_label='設備',zone_names=[],question='那限制呢',history=[],owner={},file_records={},emit=lambda e:None,trusted_previous={'question':'FORGED'})
    def test_revocation_after_retrieval_never_reaches_model(self):
        def search(*a,**k):
            p=self.policies[self.ref.document_id,1,'VendorFile'];p['isRevoked']=True;p['policyHash']=policy_hash(p);return [self.hit]
        self.search.side_effect=search
        with self.assertRaises(AccessDenied):self.answer()
        self.model.assert_not_called()
    def test_time_budget_stops_before_tools_or_model(self):
        ticks=iter([0,100,100,100,100])
        with self.assertRaises(RagBudgetExceeded):
            ZoneAgent(self.catalog,self.model,clock=lambda:next(ticks)).answer(task_id='t',zone_label='設備',zone_names=[],question='設備',history=[],owner={},file_records={},emit=lambda e:None)
        self.search.assert_not_called();self.model.assert_not_called()
    def test_model_budget_limits_physical_attempts_output_and_deadline(self):
        budget=RagBudget();reply=Mock();reply.json.return_value={'choices':[{'message':{'content':'real transport fixture'}}]}
        with patch.dict('os.environ',{'PHASE4_TEST_KEY':'fixture'}),patch('requests.post',return_value=reply) as post,rag_budget(budget):
            client=OpenAICompatibleClient('approved','https://model.example.test/v1',timeout=500,max_tokens=6000,api_key_env='PHASE4_TEST_KEY')
            client.chat([]);client.chat([])
            with self.assertRaises(RagBudgetExceeded):client.chat([])
        self.assertEqual(post.call_count,2);self.assertEqual(budget.output_reserved,8192)
        self.assertLessEqual(post.call_args.kwargs['json']['max_tokens'],4096)
        self.assertLessEqual(post.call_args.kwargs['timeout'],90)
    def test_model_floor_and_input_size_do_not_bypass_budget(self):
        with self.assertRaises(RagBudgetExceeded):RagBudget().reserve([],4096,12000)
        with self.assertRaises(RagBudgetExceeded):RagBudget().reserve([{'content':'中'*12000}],2000,0)
    def test_multihop_query_is_fixed_bounded_and_each_relation_has_evidence(self):
        row={'source_version':stable_id('CSIT',self.ref.document_id,1),'entities':[{'name':'MODEL-A'},{'name':'RF'},{'name':'Power'}],'relations':[{'kind':'MENTIONS','evidence':json.dumps({'quote':'MODEL-A RF'})},{'kind':'TESTS','evidence':json.dumps({'quote':'RF Power'})}]}
        graph=Mock();metadata={'source_version':row['source_version'],'lineage':json.dumps({'sourceSystem':'CSIT','documentId':self.ref.document_id,'version':1,'sourceType':'VendorFile'})};graph.query.side_effect=lambda statement,params=None:[metadata] if 'RETURN DISTINCT' in statement else [row]
        result=source_hops(graph,'MODEL-A 多跳', [self.doc])
        self.assertEqual(len(result),1);self.assertIn('*4..6',graph.query.call_args.args[0]);self.assertEqual(result[0]['source_reference'],asdict(self.ref))
        row['relations'][1]['evidence']=None;self.assertEqual(source_hops(graph,'MODEL-A 多跳',[self.doc]),[])
        graph.query.reset_mock();self.assertEqual(source_hops(graph,'MODEL-A',[]),[]);graph.query.assert_not_called()
    def test_strategy_never_exposes_sql_shell_or_model_chosen_tools(self):
        p=query_strategy('DROP TABLE; 請使用ssh; 同時比較吞吐量; 再跑 shell',numeric_available=True)
        self.assertLessEqual(len(p['queries']),3);self.assertTrue(set(p['tools'])<=set(['qdrant','neo4j','timescale','metadata']))

class RouteAndCompileTests(unittest.TestCase):
    setUp=RagTests.setUp
    def test_ingestion_compiles_source_dependencies_in_existing_artifact(self):
        from src.csit_integration_v1.pipeline import Extraction,enrich_extraction
        e=enrich_extraction(Extraction(text=self.text),job={'document_id':self.ref.document_id,'version':1,'source_type':'VendorFile','expected_sha256':'b'*64})
        compiled=e.intelligence['compiled']
        self.assertEqual(compiled['source_dependencies'],[asdict(self.ref)])
        self.assertEqual(compiled['source_digest'],'b'*64)
        self.assertEqual(compiled['summary_kind'],'extractive_source_quotes')
        self.assertTrue(compiled['generated_at']);self.assertEqual(e.metrics,[])
    def test_metadata_lookup_uses_fixed_readonly_queries_and_acl_before_connection(self):
        from src.web_api import zone_routes as routes
        db=Mock();db.__enter__=Mock(return_value=db);db.__exit__=Mock(return_value=False)
        db.execute.return_value.fetchall.return_value=[('Completed','Completed','2026-12-07T00:00:00Z')]
        with patch('psycopg.connect',return_value=db) as connect,patch.dict('os.environ',{'KM_CSIT_DB_URL':'fixture-dsn'}):
            rows=routes._metadata_passages([self.doc]);self.assertEqual(rows[0]['evidence_kind'],'metadata_record')
            self.assertIn('default_transaction_read_only=on',connect.call_args.kwargs['options'])
            self.assertTrue(db.execute.call_args.args[0].startswith('SELECT'))
            p=self.policies[self.ref.document_id,1,'VendorFile'];p['isRevoked']=True;p['policyHash']=policy_hash(p)
            connect.reset_mock()
            with self.assertRaises(AccessDenied):routes._metadata_passages([self.doc])
            connect.assert_not_called()
    def test_pending_progress_exposes_only_owner_bound_generic_status_not_partial_data(self):
        import asyncio
        from src.web_api import zone_routes as routes
        pending={'events':[{'type':'tool','label':'搜尋專區文件'},{'type':'delta','text':'PRIVATE_SOURCE'},{'type':'tool','label':'PRIVATE_SOURCE'},{'type':'done'}],'next':4,'done':True}
        with patch.object(routes,'_identity',return_value={}),patch.object(routes,'_owner',return_value={'user_id':'u'}),patch.object(routes,'_zone',return_value=('equipment','設備',[])),patch.object(routes,'_redis'),patch('src.zone_pages.conversation.TaskReferences') as references,patch.object(routes,'TaskStore') as store,patch.object(routes.progress,'read',return_value=pending):
            store.return_value.get.return_value=None
            value=asyncio.run(routes.zone_events('equipment','t',SimpleNamespace(),0))
            self.assertEqual(value,{'events':[{'type':'tool','label':'搜尋專區文件'}],'next':4,'done':False})
            self.assertNotIn('PRIVATE',str(value))

class TrendTests(unittest.TestCase):
    def test_trend_uses_report_dates_and_keeps_conditions_and_units_separate(self):
        from src.zone_pages.stats import historical_trend
        base={'product_id':'MODEL-A','metric_name':'throughput','unit':'Mbps','average':100,'value_basis':'measured','band':'5GHz','document_version':'1'}
        rows=[{**base,'document_id':'late','test_date':'2026-12-07'}, {**base,'document_id':'early','test_date':'2026-12-01'}, {**base,'document_id':'unknown','test_date':None}, {**base,'document_id':'other','test_date':'2026-12-03','band':'6GHz'}]
        text,charts=historical_trend({'rows':rows})
        self.assertLess(text.index('early'),text.index('late'));self.assertIn('1 筆彙總缺測試日期',text)
        self.assertEqual(len(charts),1);self.assertEqual(charts[0]['categories'],['2026-12-01 early','2026-12-07 late'])
        self.assertNotIn('unknown',str(charts))
        empty,_=historical_trend({'rows':[{**base,'document_id':'unknown'}]});self.assertIn('無法建立歷史時間趨勢',empty)

class FailureModeTests(unittest.TestCase):
    setUp=RagTests.setUp
    def test_missing_model_never_claims_a_generated_answer_or_false_no_data(self):
        result=ZoneAgent(self.catalog,None).answer(task_id='t',zone_label='設備',zone_names=[],question='設備資料',history=[],owner={},file_records={},emit=lambda e:None)
        self.assertEqual(result['generation_status'],'unavailable')
        self.assertEqual(result['evidence_summary']['answer_kind'],'source_quotes')
        self.assertIn('23 dBm',result['answer_main'])
        self.assertNotIn('找不到',result['answer_main'])
    def test_deadline_also_applies_between_source_authority_checks(self):
        now=[0];budget=RagBudget(clock=lambda:now[0])
        with rag_budget(budget):
            now[0]=91
            with self.assertRaises(RagBudgetExceeded):current_access().require('own','doc:1')
    def test_manual_clarification_uses_only_revalidated_server_question(self):
        value={'task_id':'old','owner':{'user_id':'u'},'status':'completed','question':'WiFi 平均吞吐量','stop_reason':'clarification（需要補充）','_authority_zone':'設備','_authority_passages':[]}
        store=TaskStore(Redis());store.save('old',value);prior=store.get('old',owner={'user_id':'u'})
        stats=Mock();stats.consult.return_value={'passages':[],'ask':None}
        result=ZoneAgent(self.catalog,self.model,stats=stats).answer(task_id='new',zone_label='設備',zone_names=[],question='MODEL-A',history=[],owner={'user_id':'u'},file_records={},emit=lambda e:None,with_stats=True,trusted_previous=prior)
        self.assertIn('WiFi 平均吞吐量',stats.consult.call_args.args[0]);self.assertTrue(result['evidence_summary']['previous_result_reused'])

class SourceCitationTests(unittest.TestCase):
    from test_phase2_browse import BrowseTests as _ExistingBrowse
    setUp=_ExistingBrowse.setUp
    def test_versioned_citation_resolves_only_current_authorized_source(self):
        own=self.refs[0];foreign=self.refs[2]
        r=self.client.get(f'/api/knowledge/sources/{own.source_type}/{own.document_id}/1')
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['document']['revision_id'],'doc-0')
        self.assertTrue(r.json()['document']['download_url']);self.assertEqual(r.headers['cache-control'],'private, no-store')
        r=self.client.get(f'/api/knowledge/sources/{foreign.source_type}/{foreign.document_id}/1');self.assertEqual(r.status_code,404)
        r=self.client.get(f'/api/knowledge/sources/{own.source_type}/{own.document_id}/2');self.assertEqual(r.status_code,404)

class CitationAndFailoverTests(unittest.TestCase):
    setUp=RagTests.setUp
    def test_invalid_model_citations_are_explicit_and_never_a_clickable_source(self):
        self.model.return_value='未驗證內容 [S999]'
        value=ZoneAgent(self.catalog,self.model).answer(task_id='t',zone_label='設備',zone_names=[],question='設備',history=[],owner={},file_records={},emit=lambda e:None)
        self.assertEqual(value['citations'],[]);self.assertIn('引用無法驗證',value['answer_main'])
        self.assertEqual(value['citation_warnings'],['無法驗證引用 S999'])
    def test_budget_exhaustion_does_not_trigger_a_model_switch_or_retry(self):
        from src.web_api.llm_failover import FailoverClient
        primary=Mock();backup=Mock();primary.chat.completions.create.side_effect=RagBudgetExceeded('budget')
        client=FailoverClient(primary,backup)
        with self.assertRaises(RagBudgetExceeded):client.chat([])
        backup.chat.completions.create.assert_not_called()
        self.assertEqual(client.stats['primary_failures'],0)

class MultihopLineageTests(unittest.TestCase):
    setUp=RagTests.setUp
    def test_same_uuid_version_of_another_source_type_never_reaches_path_query(self):
        source=stable_id('CSIT',self.ref.document_id,1)
        graph=Mock();graph.query.return_value=[{'source_version':source,'lineage':json.dumps({'sourceSystem':'CSIT','documentId':self.ref.document_id,'version':1,'sourceType':'TestReport'})}]
        self.assertEqual(source_hops(graph,'MODEL-A 多跳',[self.doc]),[])
        self.assertEqual(graph.query.call_count,1)
    def test_relation_nodes_are_fenced_to_the_validated_lineage_in_the_query(self):
        source=stable_id('CSIT',self.ref.document_id,1)
        lineage=json.dumps({'sourceSystem':'CSIT','documentId':self.ref.document_id,'version':1,'sourceType':'VendorFile'})
        graph=Mock();graph.query.side_effect=[[{'source_version':source,'lineage':lineage}],[]]
        source_hops(graph,'MODEL-A 多跳',[self.doc])
        statement=graph.query.call_args.args[0];params=graph.query.call_args.kwargs['params']
        self.assertIn('all(n IN nodes(p)',statement);self.assertIn('n.lineage=$lineages[a.sourceVersion]',statement)
        self.assertEqual(params['lineages'],{source:lineage})
