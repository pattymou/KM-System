"""Isolated publication faults and visibility; no live stores or authority."""
import copy
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.csit_integration_v1 import incremental_compile as inc
from src.csit_integration_v1.pipeline import Extraction, enrich_extraction
from src.csit_integration_v1.report_publication import ReportPublication, COMPILE_ACTIVE, compile_ready
from src.csit_access import ResourceRef
from src.knowledge_access import AccessDenied, knowledge_scope
from tests.knowledge_access.test_authority import fixture_context, policy, subject


class Connection:
    def __init__(self, job):self.job=job;self.checkpoints={};self.retired=False;self.pending={}
    def __enter__(self):self.pending={};return self
    def __exit__(self, kind, *_):
        if kind is None:self.checkpoints.update(self.pending)
    def execute(self, sql, params=()):
        rows=[]
        if 'km_csit_tombstones' in sql:rows=[(1,)] if self.retired else []
        elif sql.startswith('SELECT event_id,expected_sha256'):rows=[(self.job['event_id'],self.job['expected_sha256'])]
        elif sql.startswith('SELECT result'):
            value=self.checkpoints.get(params[1]);rows=[(copy.deepcopy(value),)] if value else []
        elif sql.lstrip().startswith('INSERT INTO'):self.pending[params[1]]=copy.deepcopy(params[2].obj)
        return SimpleNamespace(fetchone=lambda:rows[0] if rows else None,fetchall=lambda:rows)


class CompilationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.job={'document_id':str(uuid.uuid4()),'source_type':'EquipmentAttachment','source_entity_id':str(uuid.uuid4()),
                  'event_id':str(uuid.uuid4()),'version':1,'expected_sha256':'a'*64}
        e=enrich_extraction(Extraction(text='Metric | Value | Unit\nNovel metric | 1.250 | ns'),job=self.job)
        original=self.root/'original.json';original.write_text(json.dumps({'extraction':e.model_dump(mode='json')}))
        self.original=original;self.before=original.read_bytes()
        self.prepared=inc.prepare_revision(original,self.root/'prepared',self.job,lambda _:None)
        self.conn=Connection(self.job);self.ref=ResourceRef(self.job['document_id'],1,self.job['source_type'],self.job['source_entity_id'])
        self.stores=Mock();self.stores.write.side_effect=lambda name,*a:{'revision':self.prepared['revision'],'verified':True,'artifact':self.prepared['artifact']}
        self.save=patch.object(inc,'_save_checkpoint',side_effect=lambda connect,binding,phase,value:self.conn.checkpoints.update({phase:copy.deepcopy(value)}));self.save.start();self.addCleanup(self.save.stop)

    def publish(self, authorize=lambda _:None):
        return inc.publish_revision(self.prepared['artifact'],self.job,authorize,lambda:self.conn,self.stores)

    def test_each_store_failure_never_switches_pointer_and_resumes(self):
        for failed in ['Storage','Timescale','Neo4j','Qdrant']:
            with self.subTest(store=failed):
                self.conn.checkpoints.clear();self.stores.reset_mock()
                good=lambda name,*a:{'revision':self.prepared['revision'],'verified':True}
                def write(name,*a):
                    if name==failed:raise OSError('synthetic outage')
                    return good(name,*a)
                self.stores.write.side_effect=write
                with self.assertRaises(OSError):self.publish()
                self.assertNotIn(COMPILE_ACTIVE,self.conn.checkpoints)
                staged=self.conn.checkpoints['Compile:'+self.prepared['revision']]
                self.assertEqual(staged['status'],'STAGING_FAILED')
                written=len(staged['stores']);self.stores.reset_mock();self.stores.write.side_effect=good
                self.assertTrue(self.publish()['published']);self.assertEqual(self.stores.write.call_count,4-written)
                self.assertTrue(compile_ready(self.conn.checkpoints[COMPILE_ACTIVE]))
                self.stores.reset_mock();self.assertTrue(self.publish()['reused']);self.stores.write.assert_not_called()
                self.assertEqual(self.original.read_bytes(),self.before)

    def test_final_revocation_and_interruption_preserve_previous_pointer(self):
        for error in [PermissionError,KeyboardInterrupt]:
            self.conn.checkpoints.clear();calls=[]
            def authorize(_):
                calls.append(1)
                if len(calls)==6:raise error('synthetic interruption before publication')
            with self.assertRaises(error):self.publish(authorize)
            self.assertNotIn(COMPILE_ACTIVE,self.conn.checkpoints)
            self.assertTrue(self.publish()['published'])

    def test_corrupt_artifact_receipt_and_tombstone_fail_closed(self):
        self.conn.retired=True
        with self.assertRaises(AccessDenied):self.publish()
        self.conn.retired=False
        self.stores.verify.side_effect=ValueError('read-back mismatch')
        with self.assertRaises(ValueError):self.publish()
        self.assertNotIn(COMPILE_ACTIVE,self.conn.checkpoints)
        self.stores.verify.side_effect=None
        path=Path(self.prepared['artifact']);data=json.loads(path.read_text());data['extraction']['text']+=' changed';path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'INTEGRITY'):self.publish()

    def test_generation_change_invalidates_inflight_and_shadow_is_not_a_grant(self):
        who=subject();value=policy(self.ref);ctx,client=fixture_context(who,{(self.ref.document_id,1,self.ref.source_type):value});self.addCleanup(client.close)
        client.publication=ReportPublication(lambda:self.conn)
        with knowledge_scope(ctx):
            ctx.register('s','v1',self.ref);ctx.require('s','v1')
            self.publish()
            with self.assertRaisesRegex(AccessDenied,'GENERATION_CHANGED'):ctx.revalidate()
        value.update(policy(self.ref,permissionVersion=2,isRevoked=True))
        ctx,client2=fixture_context(who,{(self.ref.document_id,1,self.ref.source_type):value});self.addCleanup(client2.close)
        client2.publication=client.publication;ctx.register('s','v1',self.ref)
        with self.assertRaises(AccessDenied):ctx.require('s','v1')

    def test_zone_resolution_ignores_other_generations(self):
        from src.zone_pages.catalog import ZoneCatalog
        ref=ResourceRef(self.job['document_id'],1,'DocumentLibraryFile',self.job['source_entity_id'])
        def point(revision,zone):return SimpleNamespace(payload={'document_id':ref.document_id,'document_version':1,'source_type':ref.source_type,'source_entity_id':ref.source_entity_id,'topic_zone':zone,'compilation_revision':revision,'index_state':'Superseded' if revision else 'Active'})
        cat=ZoneCatalog(None,None,sources=[('fixture',None,'content',[])])
        points=[point(None,'WiFi 知識專區'),point('a'*64,'實驗室管理專區')]
        with patch.object(cat,'_points',return_value=points):
            self.assertEqual(cat.source_zones('s',ref),('wifi',))
            # Selected shadow points are allowed only by an already checked
            # publication pointer, still subject to source/department ACL.
            self.assertEqual(cat.source_zones('s',ref,'a'*64),('lab',))

    def test_shadow_deletion_filter_keeps_exact_source_entity(self):
        from src.csit_integration_v1.doclib_deletion import DeletionExecutor
        executor=DeletionExecutor(None,self.root,doclib_collection='synthetic')
        job={'source_type':self.ref.source_type,'resource':{'documentId':self.ref.document_id,'version':1,'sourceEntityId':self.ref.source_entity_id}}
        _,flt=executor._qdrant_filters(job)[-1]
        match={c.key:c.match.value for c in flt.must}
        self.assertEqual(match['source_entity_id'],self.ref.source_entity_id)
        self.assertEqual(match['document_id'],self.ref.document_id)
        self.assertEqual(match['document_version'],1)
        self.assertEqual(match['source_type'],self.ref.source_type)
        self.assertTrue(flt.must_not)

    def test_stage3a_superseded_v2_and_revoked_rollback_fail_closed_and_flag_default_off(self):
        import os
        # 1. Feature flag is OFF by default; reconcile_revision fails closed when OFF
        self.assertFalse(inc.stage3a_reconcile_enabled())
        self.assertTrue(self.publish()['published'])
        with self.assertRaisesRegex(RuntimeError, 'STAGE3A_RECONCILE_DISABLED'):
            inc.reconcile_revision(self.ref, self.job, lambda _: None, lambda: self.conn, self.stores)

        # 2. When KM_STAGE3A_COMPILE_RECONCILE=1, reconcile_revision verifies all 4 stores read-only
        with patch.dict(os.environ, {'KM_STAGE3A_COMPILE_RECONCILE': '1'}):
            self.assertTrue(inc.stage3a_reconcile_enabled())
            rec = inc.reconcile_revision(self.ref, self.job, lambda _: None, lambda: self.conn, self.stores)
            self.assertEqual(rec['status'], 'RECONCILED')
            self.assertEqual(rec['revision'], self.prepared['revision'])
            self.assertEqual(set(rec['stores'].keys()), {'Storage', 'Timescale', 'Neo4j', 'Qdrant'})

        # 3. Rollback MUST fail closed when source is revoked, tombstoned, or superseded
        with self.assertRaises(AccessDenied):
            inc.rollback_revision(self.ref, self.prepared['revision'], self.job,
                                  lambda _: (_ for _ in ()).throw(AccessDenied('KM_SOURCE_ACCESS_DENIED')),
                                  lambda: self.conn, self.stores)
        self.conn.retired = True
        with self.assertRaisesRegex(AccessDenied, 'KM_COMPILE_SOURCE_RETIRED'):
            inc.rollback_revision(self.ref, self.prepared['revision'], self.job, lambda _: None, lambda: self.conn, self.stores)
        self.conn.retired = False

        # Verify SQL binding requires index_state='Active' (rejects Superseded v2 rows)
        seen_sql = []
        orig_exec = self.conn.execute
        def spy_exec(sql, params=()):
            seen_sql.append(sql)
            return orig_exec(sql, params)
        with patch.object(self.conn, 'execute', side_effect=spy_exec):
            ReportPublication(lambda: self.conn).compilation(self.ref)
        v2_queries = [q for q in seen_sql if 'FROM km_csit_v2_jobs' in q]
        self.assertTrue(v2_queries and all("index_state='Active'" in q for q in v2_queries))
