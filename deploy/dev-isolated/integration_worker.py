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
    if any(env.get(k, '0').lower() in ('1','true') for k in ('KM_CSIT_VISION_ENABLED','KM_WORKER_CONSUME_FORMAL_QUEUE')): raise RuntimeError('禁止正式 Queue／Vision')
    if env.get('KM_CSIT_TESTREPORT_INGESTION_ENABLED')=='true':
        numeric=urlsplit(env.get('TIMESCALEDB_URL',''))
        if urlsplit(env.get('NEO4J_URI','')).hostname!='dev_neo4j' or not env.get('NEO4J_PASSWORD'):
            raise RuntimeError('TestReport 僅允許既有 DEV 圖譜認證')
        if numeric.hostname!='dev_timescaledb' or not numeric.path.startswith('/km_dev_iso_'):
            raise RuntimeError('TestReport 僅允許隔離 DEV 數值庫')
    if env.get('KM_CSIT_DOCLIB_LLM', '0').lower() in ('1','true'):
        if env.get('KM_DEV_SHARED_LLM_AUTHORIZED') != 'true': raise RuntimeError('共用模型尚未核准')
        if env.get('KM_CSIT_LLM_MODEL') != env.get('KM_DEV_LLM_APPROVED_MODEL') or not env.get('KM_CSIT_LLM_MODEL'): raise RuntimeError('模型與核准範圍不符')
        if env.get('KM_CSIT_LLM_API_KEY_FILE') != '/run/dev-llm/api-key' or env.get('KM_CSIT_LLM_BACKUP_BASE_URL'): raise RuntimeError('拒絕未核准認證或備援模型')
        if env.get('KM_CSIT_WORKER_CONCURRENCY', '1') != '1' or env.get('KM_CSIT_LLM_MAX_ATTEMPTS') != '1': raise RuntimeError('DEV 並行與嘗試次數必須為 1')
        for key, upper in [('KM_CSIT_LLM_TIMEOUT',90),('KM_CSIT_LLM_MAX_TOKENS',4096),('KM_DEV_LLM_DAILY_CALLS',20),('KM_DEV_LLM_INPUT_CHARS',20000),('KM_DEV_LLM_DAILY_INPUT_CHARS',200000)]:
            if not 0 < int(env.get(key, '0')) <= upper: raise RuntimeError('缺少或超出 DEV 模型用量限制')
        from network_guard import shared_llm_targets
        shared_llm_targets(env)


def bounded_complete(complete, env):
    """DEV 本地持久化上限；跨執行緒／程序串行，失敗亦計次，不冒充 Gateway 配額。"""
    import fcntl, json, tempfile
    from datetime import datetime, timezone
    from km_dev_integration.doclib_llm import LlmCallError
    ledger = Path(env.get('KM_DEV_LLM_USAGE_FILE', '/var/lib/km/dev-integration/llm-usage.json'))
    def call(prompt):
        if len(prompt) > int(env['KM_DEV_LLM_INPUT_CHARS']):
            raise LlmCallError('DEV_LLM_INPUT_LIMIT', 'DEV 單次輸入超出限制', False)
        ledger.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(ledger)+'.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            day = datetime.now(timezone.utc).date().isoformat()
            try:
                data = json.loads(ledger.read_text()) if ledger.exists() else {}
                if data.get('day') != day: data = {'day':day,'calls':0,'input_chars':0,'reserved_output_tokens':0}
                if data['calls'] >= int(env['KM_DEV_LLM_DAILY_CALLS']) or data['input_chars'] + len(prompt) > int(env['KM_DEV_LLM_DAILY_INPUT_CHARS']):
                    raise LlmCallError('DEV_LLM_DAILY_LIMIT', 'DEV 本地每日模型用量已達上限', False)
                data['calls'] += 1; data['input_chars'] += len(prompt)
                data['reserved_output_tokens'] += int(env['KM_CSIT_LLM_MAX_TOKENS'])
                out, name = tempfile.mkstemp(prefix='.llm-usage-', dir=ledger.parent)
                with os.fdopen(out, 'w') as f:
                    json.dump(data, f); f.flush(); os.fsync(f.fileno())
                os.replace(name, ledger)
            except LlmCallError: raise
            except Exception: raise LlmCallError('DEV_LLM_BUDGET_UNAVAILABLE', 'DEV 用量紀錄不可用，拒絕推論', False) from None
            return complete(prompt)
    return call


def main():
    validate_environment(os.environ)
    if os.getenv('KM_CSIT_DOCLIB_LLM') == '1':
        from km_dev_integration import doclib_llm
        doclib_llm.complete = bounded_complete(doclib_llm.complete, os.environ)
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
