"""純合成收件邊界與完整 Worker 初始化；不連服務、不消耗模型。"""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from src.csit_integration_v1.api import create_app
from src.csit_integration_v1.auth import ServiceIdentity
from src.csit_integration_v1.config import Settings
from src.csit_integration_v1.errors import IntegrationError


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        secret=Path(self.temp.name)/'synthetic-secret';secret.write_text('synthetic-only');secret.chmod(0o600)
        self.did=str(uuid4())
        self.env=patch.dict(os.environ,{'KM_ENV':'dev_isolated'});self.env.start();self.addCleanup(self.env.stop)
        self.settings=Settings(testreport_ingestion_enabled=True,testreport_document_ids=(self.did,),
            db_url='postgresql://test@dev_control_db/km_dev_iso_test',csit_base_url='https://csit.example.test',
            authority='https://identity.example.test',audience='km.test',outbound_audience='csit.test',
            jwks_uri='https://identity.example.test/jwks',token_url='https://identity.example.test/token',
            client_id='km-csit-integration-dev-iso',service_clients=('csit-km-ingestion-dev-iso',),
            secret_file=str(secret),storage_root='/var/lib/km/dev-integration')
        ref={'id':str(uuid4()),'number':'SYNTH','name':'Synthetic'}
        self.body=dict(eventId=str(uuid4()),eventType='TestReportCommitted',sourceSystem='CSIT',documentId=self.did,
            version=1,project=ref,case=ref,task=ref,document=dict(fileName='test.pdf',contentType='application/pdf',sizeBytes=8),
            committedAt='2026-12-03T00:00:00Z')
        self.repo=Mock()
        self.repo.response.return_value=dict(jobId='SYNTH',sourceSystem='CSIT',documentId=self.did,version=1,status='Accepted')
        self.validator=Mock();self.validator.validate.return_value=ServiceIdentity('csit-km-ingestion-dev-iso',frozenset({'km.ingestion.submit'}))

    def post(self, settings=None, body=None, auth=True):
        with TestClient(create_app(settings or self.settings,self.repo,self.validator)) as client:
            return client.post('/api/integrations/csit/v1/ingestion-jobs',json=body or self.body,
                headers={'authorization':'Bearer synthetic'} if auth else {})

    def test_pilot_works_with_legacy_flag_still_disabled(self):
        with patch('src.csit_integration_v1.access_policy.require_processing_policy') as authority:
            self.assertEqual(self.post().status_code,202)
            authority.assert_called_once_with({'document_id':self.did,'version':1},'TestReport')
            self.repo.submit.assert_called_once()

    def test_non_allowlisted_document_never_reaches_authority_or_db(self):
        with patch('src.csit_integration_v1.access_policy.require_processing_policy') as authority:
            self.assertEqual(self.post(body={**self.body,'documentId':str(uuid4())}).status_code,403)
            authority.assert_not_called();self.repo.submit.assert_not_called()

    def test_revoked_or_unavailable_policy_never_creates_job(self):
        for transient,status in [(False,403),(True,503)]:
            with patch('src.csit_integration_v1.access_policy.require_processing_policy',side_effect=IntegrationError('DENIED','Synthetic',transient)):
                self.assertEqual(self.post().status_code,status)
        self.repo.submit.assert_not_called()

    def test_anonymous_and_wrong_client_cannot_use_pilot(self):
        with patch('src.csit_integration_v1.access_policy.require_processing_policy') as authority:
            self.assertEqual(self.post(auth=False).status_code,401)
            self.validator.validate.return_value=ServiceIdentity('other-client',frozenset({'km.ingestion.submit'}))
            self.assertEqual(self.post().status_code,403)
            authority.assert_not_called();self.repo.submit.assert_not_called()

    def test_flag_off_stays_disabled_even_for_allowlisted_document(self):
        self.assertEqual(self.post(settings=replace(self.settings,testreport_ingestion_enabled=False)).status_code,503)
        self.repo.submit.assert_not_called()

    def test_pilot_requires_exact_environment_clients_storage_and_allowlist(self):
        for changes in [dict(db_url='postgresql://test@formal.invalid/km_dev_iso_test'),dict(storage_root='/tmp/elsewhere'),
                        dict(service_clients=('other',)),dict(client_id='other'),dict(testreport_document_ids=()),
                        dict(testreport_document_ids=(self.did,self.did))]:
            with self.assertRaises(ValueError):replace(self.settings,**changes).validate()
        with patch.dict(os.environ,{'KM_ENV':'production'}):
            with self.assertRaises(ValueError):self.settings.validate()

    def test_worker_initializes_registry_before_document_writers(self):
        # Execute the real entrypoint with synthetic services: the missing local
        # variable used to raise NameError before Worker.run was reached.
        from contextlib import ExitStack
        from types import SimpleNamespace
        from src.csit_integration_v1 import runtime
        import sys
        ready=Path('/tmp/km-worker-runtime-ready')
        self.assertFalse(ready.exists())
        vector=SimpleNamespace(available=True,client=Mock(),encode=Mock())
        env={'KM_CSIT_ENABLED':'true','KM_CSIT_DOCLIB_ENABLED':'true','KM_CSIT_DOCLIB_LLM':'0',
             'NEO4J_URI':'bolt://dev_neo4j:7687','NEO4J_PASSWORD':'synthetic-only',
             'TIMESCALEDB_URL':'postgresql://test@dev_timescaledb/km_dev_iso_test',
             'KM_CSIT_DOCLIB_QDRANT_COLLECTION':'dev_iso_docs','KM_CSIT_QDRANT_COLLECTION':'dev_iso_reports',
             'KM_COLLECTION_NAMESPACE':'dev_iso_','KM_CSIT_NUMERIC_RULES_FILE':str(Path(self.temp.name)/'rules.json')}
        Path(env['KM_CSIT_NUMERIC_RULES_FILE']).write_text('[]')
        constructors=['auth.ClientCredentialsProvider','client.CsitIntegrationClient','repository.Repository',
            'doclib_client.DocLibClient','doclib_pipeline.DocLibQdrantWriter','doclib_pipeline.DocLibPipeline',
            'doclib_deletion.DeletionExecutor','doclib_worker.DocLibWorker','v2_repository.V2Repository',
            'v2_pipeline.V2Pipeline','v2_pipeline.V2QdrantWriter','v2_worker.V2Processor']
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ,env))
            stack.enter_context(patch.dict(sys.modules,{'src.vector_store':SimpleNamespace(VectorStore=lambda:vector)}))
            stack.enter_context(patch.object(runtime.Settings,'from_env',return_value=replace(self.settings,enabled=True,doclib_enabled=True)))
            stack.enter_context(patch.object(runtime,'Repository'))
            stack.enter_context(patch.object(runtime.signal,'signal'))
            stack.enter_context(patch('neo4j.GraphDatabase.driver'))
            for name in constructors:stack.enter_context(patch('src.csit_integration_v1.'+name))
            run=stack.enter_context(patch('src.csit_integration_v1.worker.Worker.run',side_effect=lambda _:self.assertEqual(ready.read_text(),'ready')))
            runtime.worker();run.assert_called_once()
        self.assertFalse(ready.exists())
