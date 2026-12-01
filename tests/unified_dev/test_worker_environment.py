import importlib.util
from pathlib import Path
import unittest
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

 def test_existing_constructor_and_actual_dimension_are_explicit(self):
  source=p.read_text()
  self.assertIn('super().__init__(model_name="/run/dev-model")',source)
  self.assertIn('self.VECTOR_DIM = self.vector_dim = int(self.model.get_sentence_embedding_dimension())',source)
