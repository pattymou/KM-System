"""沿用既有 CSIT Worker／CPU 編碼器，僅替換隔離 DEV 的設定接點。"""
import os
from urllib.parse import urlsplit
from pathlib import Path


def validate_environment(env):
    if env.get('KM_ENV') != 'dev_isolated': raise RuntimeError('拒絕未識別環境')
    db = urlsplit(env.get('KM_CSIT_DB_URL', ''))
    q = urlsplit(env.get('QDRANT_URL', ''))
    if db.hostname != 'dev_control_db' or not db.path.startswith('/km_dev_iso_'): raise RuntimeError('拒絕非 DEV metadata DB')
    if q.hostname != 'dev_qdrant' or not env.get('QDRANT_API_KEY'): raise RuntimeError('拒絕非 DEV 向量庫或缺少認證')
    if not env.get('KM_CSIT_QDRANT_COLLECTION', '').startswith('dev_iso_'): raise RuntimeError('拒絕非 DEV collection')
    if env.get('KM_CSIT_EMBEDDING_MODEL') != '/run/dev-model': raise RuntimeError('僅允許核准離線模型')
    if any(env.get(k, '0').lower() in ('1','true') for k in ('KM_CSIT_DOCLIB_LLM','KM_CSIT_VISION_ENABLED','KM_WORKER_CONSUME_FORMAL_QUEUE')): raise RuntimeError('禁止正式 Queue／LLM／Vision')


def main():
    validate_environment(os.environ)
    from src import vector_store
    from qdrant_client import QdrantClient

    class DevVectorStore(vector_store.VectorStore):
        def __init__(self): super().__init__(model_name="/run/dev-model")
        def _configured_model_name(self): return '/run/dev-model'
        def _init_qdrant(self):
            self.VECTOR_DIM = self.vector_dim = int(self.model.get_sentence_embedding_dimension())
            self.COLLECTION_NAME = os.environ['KM_CSIT_QDRANT_COLLECTION']
            self.client = QdrantClient(url=os.environ['QDRANT_URL'], api_key=os.environ['QDRANT_API_KEY'], timeout=30)
            self._ensure_collection()
            Path("/tmp/km-worker-model-ready").write_text(str(self.VECTOR_DIM))
    vector_store.VectorStore = DevVectorStore
    from km_dev_integration.runtime import worker
    worker()


if __name__ == '__main__': main()
