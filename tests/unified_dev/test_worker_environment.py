import importlib.util
from pathlib import Path
import unittest
import sys,json,tempfile,threading,time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from src.csit_integration_v1 import doclib_llm
p=Path(__file__).resolve().parents[2]/'deploy/dev-isolated/integration_worker.py'
s=importlib.util.spec_from_file_location('isolated_worker',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class WorkerEnvironmentTests(unittest.TestCase):
 def env(self):return {'KM_ENV':'dev_isolated','KM_CSIT_DB_URL':'postgresql://user@dev_control_db/km_dev_iso_integration','QDRANT_URL':'http://dev_qdrant:6333','QDRANT_API_KEY':'unit-test-only','KM_CSIT_QDRANT_COLLECTION':'dev_iso_csit','KM_CSIT_EMBEDDING_MODEL':'/run/dev-model'}
 def test_explicit_isolated_targets(self):m.validate_environment(self.env())
 def test_formal_database_vector_or_collection_rejected(self):
  for k,v in [('KM_CSIT_DB_URL','postgresql://user@formal.invalid/km_control'),('QDRANT_URL','http://formal.invalid:6333'),('KM_CSIT_QDRANT_COLLECTION','knowledge_base')]:
   e=self.env();e[k]=v
   with self.assertRaises(RuntimeError):m.validate_environment(e)
 def test_external_model_and_formal_queue_rejected(self):
  for k,v in [('KM_CSIT_EMBEDDING_MODEL','remote/model'),('KM_WORKER_CONSUME_FORMAL_QUEUE','true'),('KM_CSIT_DOCLIB_LLM','1')]:
   e=self.env();e[k]=v
   with self.assertRaises(RuntimeError):m.validate_environment(e)

 def test_pilot_graph_and_numeric_targets_must_both_be_isolated(self):
  e={**self.env(),'KM_CSIT_TESTREPORT_INGESTION_ENABLED':'true','NEO4J_URI':'bolt://dev_neo4j:7687',
     'NEO4J_PASSWORD':'synthetic-only','TIMESCALEDB_URL':'postgresql://test@dev_timescaledb/km_dev_iso_test'}
  m.validate_environment(e)
  for k,v in [('NEO4J_URI','bolt://formal.invalid:7687'),('NEO4J_PASSWORD',''),
              ('TIMESCALEDB_URL','postgresql://test@formal.invalid/km_dev_iso_test'),
              ('TIMESCALEDB_URL','postgresql://test@dev_timescaledb/formal')]:
   with self.assertRaises(RuntimeError):m.validate_environment({**e,k:v})

 def test_existing_constructor_and_actual_dimension_are_explicit(self):
  source=p.read_text()
  self.assertIn('super().__init__(model_name="/run/dev-model")',source)
  self.assertIn('self.VECTOR_DIM = self.vector_dim = int(self.model.get_sentence_embedding_dimension())',source)


class SharedLLMLimitsTests(unittest.TestCase):
 def limits(self,root):return {'KM_DEV_LLM_USAGE_FILE':str(Path(root)/'usage.json'),'KM_DEV_LLM_DAILY_CALLS':'2','KM_DEV_LLM_INPUT_CHARS':'10','KM_DEV_LLM_DAILY_INPUT_CHARS':'15','KM_CSIT_LLM_MAX_TOKENS':'100'}
 def wrapper(self,fn,env):
  with patch.dict(sys.modules,{'km_dev_integration.doclib_llm':doclib_llm}):return m.bounded_complete(fn,env)
 def test_failures_consume_budget_and_restart_does_not_reset(self):
  with tempfile.TemporaryDirectory() as root:
   env=self.limits(root)
   def fail(prompt):raise RuntimeError('合成失敗')
   f=self.wrapper(fail,env)
   with self.assertRaises(RuntimeError):f('test')
   g=self.wrapper(lambda _: 'ok',env);self.assertEqual(g('test'),'ok')
   with self.assertRaises(doclib_llm.LlmCallError) as e:g('test')
   self.assertEqual(e.exception.code,'DEV_LLM_DAILY_LIMIT')
 def test_input_and_corrupt_ledger_fail_closed(self):
  with tempfile.TemporaryDirectory() as root:
   env=self.limits(root);f=self.wrapper(lambda _:self.fail('不得送出推論'),env)
   with self.assertRaises(doclib_llm.LlmCallError):f('x'*11)
   Path(env['KM_DEV_LLM_USAGE_FILE']).write_text('{')
   with self.assertRaises(doclib_llm.LlmCallError) as e:f('test')
   self.assertEqual(e.exception.code,'DEV_LLM_BUDGET_UNAVAILABLE')
 def test_concurrent_requests_are_serialized(self):
  with tempfile.TemporaryDirectory() as root:
   active=0;maximum=0
   def call(prompt):
    nonlocal active,maximum
    active+=1;maximum=max(maximum,active);time.sleep(.03);active-=1;return 'ok'
   f=self.wrapper(call,self.limits(root))
   with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(list(pool.map(f,['one','two'])),['ok','ok'])
   self.assertEqual(maximum,1)
 def test_llm_requires_owner_policy_and_bounded_config(self):
  env=WorkerEnvironmentTests().env();env.update({'KM_CSIT_DOCLIB_LLM':'1','KM_DEV_SHARED_LLM_AUTHORIZED':'true','KM_CSIT_LLM_MODEL':'synthetic-model','KM_DEV_LLM_APPROVED_MODEL':'synthetic-model','KM_CSIT_LLM_API_KEY_FILE':'/run/dev-llm/api-key','KM_CSIT_LLM_MAX_ATTEMPTS':'1','KM_CSIT_LLM_TIMEOUT':'60','KM_CSIT_LLM_MAX_TOKENS':'4096','KM_DEV_LLM_DAILY_CALLS':'12','KM_DEV_LLM_INPUT_CHARS':'20000','KM_DEV_LLM_DAILY_INPUT_CHARS':'100000'})
  with patch.dict(sys.modules,{'network_guard':type('Guard',(),{'shared_llm_targets':staticmethod(lambda e: [('198.51.100.10','18080')])})}):m.validate_environment(env)
  for key,value in [('KM_DEV_SHARED_LLM_AUTHORIZED','false'),('KM_CSIT_WORKER_CONCURRENCY','2'),('KM_CSIT_LLM_MAX_ATTEMPTS','3'),('KM_CSIT_LLM_TIMEOUT','0'),('KM_CSIT_LLM_MAX_TOKENS','10000'),('KM_CSIT_LLM_MODEL','unapproved'),('KM_CSIT_LLM_BACKUP_BASE_URL','https://unapproved.invalid')]:
   with self.assertRaises(RuntimeError):m.validate_environment({**env,key:value})
