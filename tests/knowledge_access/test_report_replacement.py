"""Fault-injected V2 publication and existing-store staging; no runtime DBs."""
import copy
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from src.csit_access import ResourceRef
from src.knowledge_access import AccessDenied,knowledge_scope
from src.csit_integration_v1.errors import IntegrationError,LeaseLost
from src.csit_integration_v1.pipeline import Extraction
from src.csit_integration_v1.v2_pipeline import V2Pipeline
from src.csit_integration_v1.v2_reports import prepare
from src.csit_integration_v1.report_publication import ReportPublication,publish_predecessor,ready
from src.csit_integration_v1.v2_repository import V2Repository
from src.csit_integration_v1.config import Settings
from test_authority import policy,subject,fixture_context

TEXT=('Report Code: SAME-HEADER | Owning Department: Untrusted\n'
      'Equipment: Device (Model) | DUT: Widget\n'
      'Test Item 1: DL Throughput | Measured: 123.4 Mbps | Limit: >= 100.0 Mbps | Result: PASS\n'
      'Overall Verdict: PASS | Failure Count: 0\n')


def job():
    did=str(uuid.uuid4())
    return {'document_id':did,'version':2,'source_type':'TestReport','source_entity_id':str(uuid.uuid4()),
            'event_id':str(uuid.uuid4()),'csit_job_id':str(uuid.uuid4()),'lease_token':str(uuid.uuid4()),
            'expected_sha256':'a'*64,'content_sha256':'a'*64,'original_file_name':'same.pdf','file_size_bytes':100,
            'request_payload':{'occurredAt':'2026-12-04T00:00:00Z','supersedes':{'oldDocumentId':did,'oldVersion':1,'oldSha256':'b'*64}}}


class Cursor:
    def __init__(self,rows=()):self.rows=rows
    def fetchone(self):return self.rows[0] if self.rows else None
    def fetchall(self):return list(self.rows)


class Connection:
    def __init__(self):self.rows=[];self.conflict=False;self.tombstone=False;self.prior=['b'*64];self.calls=[]
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,sql,params=()):
        self.calls.append((sql,params))
        if 'km_csit_tombstones' in sql:return Cursor([(1,)] if self.tombstone else [])
        if 'storage_references,document_id,version' in sql:return Cursor(self.rows)
        if 'event_id<>%s AND' in sql:return Cursor([(1,)] if self.conflict else [])
        if 'AS digest' in sql:return Cursor([{'digest':d} for d in self.prior])
        return Cursor()


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.job=job();self.ref=ResourceRef(self.job['document_id'],2,'TestReport');self.conn=Connection()
        self.fence=ReportPublication(lambda:self.conn)
        self.refs={'Storage':{'artifact':'normalized.json'},'Qdrant':{'indexId':'index','pointCount':1},'Neo4j':{'entityIds':['report']},'Timescale':{'table':'km_test.test_run','testRunId':'run'}}

    def test_staging_and_failed_new_version_never_visible_old_remains_visible(self):
        for status in ['Accepted','Processing','Failed','Deleted']:
            self.conn.rows=[('event',status,'Pending',self.refs,self.ref.document_id,2)]
            with self.subTest(status=status),self.assertRaises(AccessDenied):self.fence.current(self.ref)
        self.conn.rows=[]
        self.assertEqual(self.fence.current(ResourceRef(self.ref.document_id,1,'TestReport')),'v1')

    def test_all_stores_required_and_publication_retires_old_even_before_cleanup(self):
        self.conn.rows=[('new','Completed','Active',self.refs,self.ref.document_id,2)]
        self.assertEqual(self.fence.current(self.ref),'new')
        with self.assertRaisesRegex(AccessDenied,'RETIRED'):self.fence.current(ResourceRef(self.ref.document_id,1,'TestReport'))
        self.conn.rows=[('new','Completed','Active',{'Qdrant':{}},self.ref.document_id,2)]
        with self.assertRaises(AccessDenied):self.fence.current(self.ref)
        self.conn.tombstone=True
        with self.assertRaises(AccessDenied):self.fence.current(self.ref)

    def test_unknown_metadata_database_fails_closed(self):
        with self.assertRaisesRegex(AccessDenied,'UNAVAILABLE'):ReportPublication(Mock(side_effect=OSError())).current(self.ref)

    def test_exact_predecessor_and_stable_locks_before_retirement(self):
        publish_predecessor(self.conn,self.job,self.refs)
        queries=[q for q,p in self.conn.calls]
        self.assertTrue('advisory' in queries[0]);self.assertIn("index_state='Superseded'",queries[-1])
        for mutate in [('conflict',True),('prior',['c'*64]),('tombstone',True)]:
            c=Connection();setattr(c,*mutate)
            with self.subTest(mutate=mutate),self.assertRaises(IntegrationError):publish_predecessor(c,self.job,self.refs)
            self.assertFalse(any(q.startswith('UPDATE') for q,p in c.calls))

    def test_incomplete_and_backward_publications_do_not_touch_predecessor(self):
        for refs,version in [({'Storage':{'artifact':'x'}},2),(self.refs,1)]:
            j={**self.job,'version':version}
            with self.assertRaises(IntegrationError):publish_predecessor(self.conn,j,refs)
        self.assertFalse(any(q.startswith('UPDATE') for q,p in self.conn.calls))

    def test_generation_change_invalidates_inflight_work(self):
        policies={(self.ref.document_id,2,'TestReport'):policy(self.ref)}
        context,client=fixture_context(subject(),policies);self.addCleanup(client.close)
        context.register('report','v2',self.ref)
        client.publication=self.fence
        self.conn.rows=[('generation1','Completed','Active',self.refs,self.ref.document_id,2)]
        with knowledge_scope(context):
            context.require('report','v2')
            self.conn.rows=[('generation2','Completed','Active',self.refs,self.ref.document_id,2)]
            with self.assertRaisesRegex(AccessDenied,'GENERATION_CHANGED'):context.revalidate()

    def test_store_scope_is_shared_with_verified_deletion(self):
        from src.csit_integration_v1.report_publication import store_scope
        from src.csit_integration_v1.doclib_deletion import DeletionExecutor
        c=self.conn
        with store_scope(lambda:c,self.ref.document_id,2):pass
        expected='km-report-write:'+self.ref.document_id+':2'
        self.assertEqual(c.calls[-1][1],(expected,))
        executor=DeletionExecutor(SimpleNamespace(connect=lambda:c),'unused')
        executor._run=Mock(return_value={'cleanupVerified':True})
        result=executor.run({'source_type':'TestReport','resource':{'documentId':self.ref.document_id,'version':2}})
        self.assertTrue(result['cleanupVerified'])
        self.assertEqual(c.calls[-1][1],(expected,))
        executor._run.assert_called_once()

    def test_finish_publishes_and_enqueues_in_one_transaction_after_lease_check(self):
        c=self.conn;j=self.job;calls=[]
        def execute(sql,params=()):
            calls.append(sql)
            if sql.startswith('UPDATE km_csit_v2_jobs SET status='):return Cursor([j])
            return Connection.execute(c,sql,params)
        c.execute=execute
        repo=object.__new__(V2Repository);repo.connect=lambda:c
        repo._owned_job=Mock(return_value=j);repo._enqueue=Mock()
        repo.finish_job(j,{'result':'fixture'},self.refs)
        repo._owned_job.assert_called_once_with(c,j)
        repo._enqueue.assert_called_once()
        self.assertTrue(any('index_state=\'Superseded\'' in q for q in calls))
        repo._enqueue.reset_mock();repo._owned_job.side_effect=LeaseLost()
        with self.assertRaises(LeaseLost):repo.finish_job(j,{},self.refs)
        repo._enqueue.assert_not_called()


class StagingTests(unittest.TestCase):
    def setUp(self):
        self.job=job();self.ref=ResourceRef(self.job['document_id'],2,'TestReport');self.policy=policy(self.ref)

    def test_same_header_is_scoped_by_source_version_and_values_come_from_parser(self):
        pkg,extraction,lineage=prepare(Path('same.pdf'),Extraction(text=TEXT),self.job,self.policy)
        older=copy.deepcopy(self.job);older['version']=1
        old,_,_=prepare(Path('same.pdf'),Extraction(text=TEXT),older,policy(ResourceRef(self.ref.document_id,1,'TestReport')))
        self.assertNotEqual(pkg['test_run']['test_run_id'],old['test_run']['test_run_id'])
        self.assertEqual(pkg['document']['document_id'],'CSIT:'+self.ref.document_id)
        self.assertEqual(pkg['measurements'][0]['value'],123.4)
        self.assertEqual(pkg['policy']['owner_department'],'RD-A')
        self.assertEqual(lineage['sourceEntityId'],self.job['source_entity_id'])
        self.assertFalse(pkg['test_run'].get('project_id'))

    def test_registered_workbook_parser_receives_authoritative_policy(self):
        from openpyxl import Workbook
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.xlsx';wb=Workbook();ws=wb.active;ws.title='3. Test Result Summary'
            for cell,value in {'A3':'Test Case','A4':'Band','A5':'Bandwidth','A6':'WAN Interface','A7':'Time Slot',
                               'A8':'TCP\n(Mbps)','B8':'DL','C3':'1','C4':'n79_4.85GHz','C5':100,
                               'C6':'Ether-WAN','C7':'DDDSU (4:1)','C8':705}.items():ws[cell]=value
            wb.save(path)
            j={**self.job,'original_file_name':'SIT-TR-SC-NR-Throughput-Fixture-EV-V2.xlsx',
               'expected_sha256':sha256(path.read_bytes()).hexdigest()}
            pkg,typed,_=prepare(path,Extraction(text='Source workbook'),j,self.policy)
            self.assertTrue(pkg['measurements'])
            self.assertEqual(pkg['measurements'][0]['value'],705)
            self.assertEqual(pkg['policy']['owner_department'],'RD-A')
            self.assertTrue(typed.entities)
            self.assertEqual(pkg['test_run']['source_record_id'],self.ref.document_id+':v2')

    def test_numeric_same_version_conflict_is_terminal_and_never_enables_replace(self):
        from src.csit_integration_v1.v2_reports import ReportStores
        from src.report_numeric.timescale import ConflictError
        pkg,_,_=prepare(Path('same.pdf'),Extraction(text=TEXT),self.job,self.policy)
        writer=ReportStores(lambda:Connection(),Mock())
        with patch('src.report_numeric.timescale.write_package',side_effect=ConflictError()) as write:
            with self.assertRaises(IntegrationError) as caught:writer.numeric(pkg)
            self.assertFalse(caught.exception.retryable)
            self.assertFalse(write.call_args.kwargs['allow_csit_replace'])
            self.assertFalse(write.call_args.kwargs['provision_schema'])

    def test_unsupported_report_is_not_completed_as_text_only(self):
        with self.assertRaises(IntegrationError):prepare(Path('same.pdf'),Extraction(text='Unrecognized'),self.job,self.policy)

    def test_pipeline_each_store_failure_never_completes_or_retires_old(self):
        for failed in ['Timescale','Neo4j','Qdrant','Deleted','LeaseLost',None]:
            with self.subTest(store=failed),tempfile.TemporaryDirectory() as tmp:
                settings=__import__('dataclasses').replace(Settings(),storage_root=Path(tmp))
                repo=Mock();repo.connect=lambda:Connection();repo.overrides_job.return_value={}
                repo.file_deleted_job.return_value=failed=='Deleted'
                if failed in {'Deleted','LeaseLost'}:repo.checkpoint_job.side_effect=LeaseLost()
                client=Mock()
                def download(j,path):path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'%PDF-fixture');return 'a'*64
                client.download_v2.side_effect=download
                numeric=Mock(return_value={'testRunId':'run','table':'km_test.test_run'});graph=Mock();graph.write.return_value={'entityIds':['one'],'relationCount':1}
                qdrant=Mock();qdrant.write.return_value={'indexId':'index','pointCount':1}
                if failed=='Timescale':numeric.side_effect=OSError()
                if failed=='Neo4j':graph.write.side_effect=OSError()
                if failed=='Qdrant':qdrant.write.side_effect=OSError()
                pipeline=V2Pipeline(settings,repo,client,qdrant,parser=SimpleNamespace(parse=lambda *a:Extraction(text=TEXT)),reports=SimpleNamespace(numeric=numeric,graph=graph,discard=Mock()))
                with patch('src.csit_integration_v1.access_policy.require_processing_policy',return_value=self.policy),patch('src.csit_integration_v1.v2_pipeline.validate_v2_file'),patch('src.csit_integration_v1.v2_pipeline.pdf_ocr.apply',side_effect=lambda parsed,*a:(parsed,None,False)),patch('src.csit_integration_v1.v2_pipeline.validate_result_v2'),patch('src.csit_integration_v1.v2_pipeline.build_result_v2',return_value={'metadataSchemaVersion':'2.0','sourceSpecific':{}}):
                    if failed:
                        with self.assertRaises(LeaseLost if failed in {'Deleted','LeaseLost'} else IntegrationError):pipeline.run(self.job)
                        repo.finish_job.assert_not_called()
                    else:
                        pipeline.run(self.job)
                        self.assertTrue(ready(repo.finish_job.call_args.args[2]))
                qdrant.set_state.assert_not_called();repo.retire_old.assert_not_called()
                if failed=='Deleted':pipeline.reports.discard.assert_called_once_with(self.job)
                else:pipeline.reports.discard.assert_not_called()
