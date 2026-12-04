"""Deployment entrypoints. No fake auth handler or automatic runtime DDL."""
import json,threading,signal,os,logging
from pathlib import Path
import psycopg
from .config import Settings
from .repository import Repository
from .api import create_app

def application():
    s=Settings.from_env();s.validate()
    doclib=None
    if s.doclib_enabled or os.getenv("KM_CSIT_DOCLIB_ROUTES")=="1":
        from .v2_repository import V2Repository
        doclib=V2Repository(s.db_url)
    return create_app(s,Repository(s.db_url),doclib=doclib)

def _cache_clear(resource):
    """Search results are cached in Redis by query text, so a deleted source invalidates the whole search cache (entries also expire by TTL).
    The worker has no application cache module; it clears through KM_CSIT_DOCLIB_REDIS_URL. Without that setting nothing is cleared and 0 is returned.
    The file-based QA cache is not Redis and is not covered."""
    url=os.getenv("KM_CSIT_DOCLIB_REDIS_URL")
    if not url:
        logging.getLogger("km.csit.doclib").warning("KM_CSIT_DOCLIB_REDIS_URL is not set: the search cache was not cleared")
        return 0
    import redis
    client=redis.from_url(url,decode_responses=True)
    try:return sum(1 for key in client.scan_iter("search:*",count=500) if client.delete(key))
    finally:client.close()

def _cache_check(resource):
    """After the search cache was cleared: no cached search entry may still mention the deleted source. Entries are looked at, not trusted to be gone."""
    url=os.getenv("KM_CSIT_DOCLIB_REDIS_URL")
    ident=str(resource.get("documentFileId") or resource.get("documentId") or "")
    if not url or not ident:return 0
    import redis
    client=redis.from_url(url,decode_responses=True)
    try:
        left=0
        for key in client.scan_iter("search:*",count=500):
            try:value=client.get(key)
            except Exception:continue # an entry of another type holds no search result
            if isinstance(value,str) and ident in value:left+=1
        return left
    finally:client.close()

def worker():
    from .auth import ClientCredentialsProvider
    from .client import CsitIntegrationClient
    from .pipeline import Pipeline
    from .worker import Worker
    from .writers import StorageWriter,QdrantWriter,Neo4jWriter,TimescaleWriter
    s=Settings.from_env();s.validate()
    if not s.enabled:raise SystemExit("Integration disabled; M2M Client Credentials pending")
    from src.collection_registry import CollectionRegistry
    collections=CollectionRegistry.from_environment()
    repo=Repository(s.db_url);repo.check_schema()
    auth=ClientCredentialsProvider(s);client=CsitIntegrationClient(s,auth)
    writers={"storage":StorageWriter(s.storage_root)}
    # The isolated pilot reuses existing DEV credentials; no formal defaults.
    isolated_pilot=os.getenv('KM_ENV')=='dev_isolated' and s.testreport_ingestion_enabled
    graph_uri=os.getenv('KM_CSIT_NEO4J_URI') or (os.getenv('NEO4J_URI') if isolated_pilot else None)
    graph_database=os.getenv('KM_CSIT_NEO4J_DATABASE','neo4j')
    dsn=None
    if isolated_pilot:
        from urllib.parse import urlsplit
        if urlsplit(graph_uri or '').hostname!='dev_neo4j' or urlsplit(os.getenv('TIMESCALEDB_URL','')).hostname!='dev_timescaledb':
            raise SystemExit('TestReport pilot requires isolated graph and numeric writers')
    # Mandatory downstream settings belong to the approved target KM data-zone deployment.
    from src.vector_store import VectorStore
    vector=VectorStore()
    if not vector.available or vector.client is None:raise SystemExit("Qdrant unavailable")
    writers["qdrant"]=QdrantWriter(vector.client,os.environ["KM_CSIT_QDRANT_COLLECTION"],vector.encode,s.chunk_size)
    if graph_uri:
        from neo4j import GraphDatabase
        secret=Path(os.environ['KM_CSIT_NEO4J_SECRET_FILE']).read_text().strip() if os.getenv('KM_CSIT_NEO4J_SECRET_FILE') else (os.environ['NEO4J_PASSWORD'] if isolated_pilot else '')
        if not secret:raise SystemExit('Graph writer credential required')
        driver=GraphDatabase.driver(graph_uri,auth=(os.getenv('KM_CSIT_NEO4J_USER',os.getenv('NEO4J_USER','neo4j')),secret))
        writers["neo4j"]=Neo4jWriter(driver,graph_database)
    if os.getenv("KM_CSIT_TIMESCALE_DSN_FILE"):
        dsn=Path(os.environ["KM_CSIT_TIMESCALE_DSN_FILE"]).read_text().strip()
    elif isolated_pilot:
        dsn=os.environ['TIMESCALEDB_URL']
    if dsn:
        if isolated_pilot:
            from psycopg.conninfo import conninfo_to_dict
            target=conninfo_to_dict(dsn)
            if target.get('host')!='dev_timescaledb' or not target.get('dbname','').startswith('km_dev_iso_'):
                raise SystemExit('TestReport pilot numeric DSN outside isolated DEV')
        writers["timescale"]=TimescaleWriter(lambda:psycopg.connect(dsn))
        if isolated_pilot:
            from .pdf_projection import PdfReportWriter
            writers['report_package']=PdfReportWriter(lambda:psycopg.connect(dsn,autocommit=True))
    rules=json.loads(Path(os.environ["KM_CSIT_NUMERIC_RULES_FILE"]).read_text())
    reports=None
    if os.getenv("KM_CSIT_REPORT_TEMPLATES")=="1":
        # Registered report templates (src/report_numeric): needs the TimescaleDB, Neo4j and Qdrant targets together.
        if "timescale" not in writers or "neo4j" not in writers:raise SystemExit("Report templates need KM_CSIT_TIMESCALE_DSN_FILE and KM_CSIT_NEO4J_URI")
        from .report_adapter import ReportAdapter
        reports=ReportAdapter(lambda:psycopg.connect(dsn,autocommit=True),driver,vector.client)
    pipeline=Pipeline(s,repo,client,writers,numeric_rules=rules,reports=reports)
    doclib_worker=None
    if s.doclib_enabled:
        # Spec v1.3 document-library ingestion + verified deletion. Same M2M identity, own tables, own switch.
        from .v2_repository import V2Repository
        from .doclib_client import DocLibClient
        from .doclib_pipeline import DocLibPipeline,DocLibQdrantWriter
        from .doclib_deletion import DeletionExecutor
        from .doclib_worker import DocLibWorker
        from .v2_pipeline import V2Pipeline,V2QdrantWriter
        from .v2_worker import V2Processor
        from .doclib_metadata import make_semantic_extractor
        drepo=V2Repository(s.db_url);drepo.check_schema()
        collection=collections.documents
        qwriter=DocLibQdrantWriter(vector.client,collection,vector.encode,s.chunk_size);qwriter.ensure_index()
        v2writer=V2QdrantWriter(vector.client,collection,vector.encode,s.chunk_size,extra_collections=collections.reports);v2writer.ensure_index()
        semantic=None
        if os.getenv("KM_CSIT_DOCLIB_LLM")=="1":
            from .doclib_llm import complete
            semantic=make_semantic_extractor(complete)
        dclient=DocLibClient(s,auth)
        report_collections=collections.reports
        executor=DeletionExecutor(drepo,s.storage_root,qdrant=vector.client,doclib_collection=collection,report_collections=report_collections,
            neo4j_driver=driver if graph_uri else None,neo4j_database=graph_database,
            timescale_connect=(lambda:psycopg.connect(dsn)) if dsn else None,cache_clear=_cache_clear,cache_check=_cache_check)
        from .image_reader import ImageReader
        vision=None
        if os.getenv("KM_CSIT_VISION_ENABLED")=="1" and os.getenv("KM_CSIT_LLM_BASE_URL"):
            from .doclib_llm import describe_image
            vision=describe_image
        images=ImageReader(vision=vision) if os.getenv("KM_CSIT_IMAGES_ENABLED")=="1" else None
        report_stores=None
        if dsn and 'neo4j' in writers:
            from .v2_reports import ReportStores
            report_stores=ReportStores(lambda:psycopg.connect(dsn),writers['neo4j'])
        v2=V2Processor(s,drepo,V2Pipeline(s,drepo,dclient,v2writer,semantic=semantic,images=images,reports=report_stores,knowledge_writer=writers.get("neo4j")),v2writer,report_collections=report_collections,client=dclient,semantic=semantic)
        doclib_worker=DocLibWorker(s,drepo,dclient,DocLibPipeline(s,drepo,dclient,qwriter,semantic=semantic,knowledge_writer=writers.get("neo4j")),executor,extra_steps=v2.steps())
        worker_obj_tombstones=drepo
    stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,lambda *_:stop.set())
    logging.basicConfig(level=logging.INFO)
    threads=[]
    if doclib_worker is not None:
        t=threading.Thread(target=doclib_worker.run,args=(stop,),daemon=True);t.start();threads.append(t)
    # The model marker alone precedes downstream setup and is not worker readiness.
    ready=Path('/tmp/km-worker-runtime-ready') if os.getenv('KM_ENV')=='dev_isolated' else None
    if ready is not None:ready.write_text('ready')
    try:Worker(s,repo,client,pipeline,tombstones=worker_obj_tombstones if doclib_worker is not None else None).run(stop)
    finally:
        if ready is not None:ready.unlink(missing_ok=True)
        stop.set()
        for t in threads:t.join(10)
        client.close();auth.close()
if __name__=="__main__":worker()
