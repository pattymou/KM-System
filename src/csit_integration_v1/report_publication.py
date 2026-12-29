"""Report visibility fence in the existing job database; never an ACL grant.

Only the completion transaction publishes staged stores. CSIT authorization is
still mandatory. Failure of this local fence must never expose staging data.
"""
from src.knowledge_access import AccessDenied
from .errors import IntegrationError
from contextlib import contextmanager

STORES = frozenset({'Storage', 'Qdrant', 'Neo4j', 'Timescale'})
COMPILE_ACTIVE = 'CompileActive'


def compilation_bindings(c, ref):
    """Reuse the exact completed ingestion's checkpoint table; never invent a job."""
    if c.execute('SELECT 1 FROM km_csit_tombstones WHERE source_type=%s AND (source_key=%s OR source_key LIKE %s) LIMIT 1',
                 (ref.source_type,ref.document_id,f'{ref.document_id}:{ref.version}:%')).fetchone():
        raise AccessDenied('KM_COMPILE_SOURCE_RETIRED')
    candidates=[]
    queries=[('km_csit_v2_checkpoints','event_id',"SELECT event_id,expected_sha256 FROM km_csit_v2_jobs WHERE document_id=%s AND version=%s AND source_type=%s AND status='Completed' AND index_state='Active'",(ref.document_id,ref.version,ref.source_type))]
    if ref.source_type=='TestReport':
        queries.append(('km_csit_phase_checkpoints','job_id',"SELECT job_id,content_sha256 FROM km_csit_ingestion_jobs WHERE document_id=%s AND version=%s AND status='Completed'",(ref.document_id,ref.version)))
    if ref.source_type=='DocumentLibraryFile' and ref.version==1:
        queries.append(('km_csit_doclib_checkpoints','csit_job_id',"SELECT csit_job_id,expected_sha256 FROM km_csit_doclib_jobs WHERE document_file_id=%s AND status='Completed'",(ref.document_id,)))
    if ref.source_entity_id:
        table,column,sql,params=queries[0]
        queries[0]=(table,column,sql+' AND source_entity_id=%s',(*params,ref.source_entity_id))
    for table,column,sql,params in queries:
        for row in c.execute(sql,params).fetchall():
            values=list(row.values()) if isinstance(row,dict) else row
            candidates.append((table,column,str(values[0]),values[1]))
    return candidates


def compilation_binding(c,ref):
    candidates=compilation_bindings(c,ref)
    if len(candidates)>1:raise AccessDenied('KM_COMPILE_SOURCE_AMBIGUOUS')
    return candidates[0] if candidates else None


def compile_checkpoint(c, binding, name):
    table,column,key,_=binding
    row=c.execute(f'SELECT result FROM {table} WHERE {column}=%s AND phase=%s',(key,name)).fetchone()
    return (row['result'] if isinstance(row,dict) else row[0]) if row else None


def compile_ready(value):
    import re
    if not isinstance(value,dict) or value.get('status')!='PUBLISHED':return False
    revision=value.get('revision','');stores=value.get('stores',{})
    return (isinstance(stores,dict) and isinstance(revision,str) and re.fullmatch('[0-9a-f]{64}',revision) is not None
            and STORES<=stores.keys() and all(isinstance(stores[k],dict) and stores[k].get('revision')==revision and stores[k].get('verified') is True for k in STORES))


@contextmanager
def store_scope(connect, document_id, version):
    """Serialize report writes with verified deletion across worker processes.

    The tombstone intake may still cancel a writer immediately. Cleanup waits
    until that writer has left its store calls, so it cannot verify too early.
    A crashed process releases the PostgreSQL transaction lock automatically.
    """
    with connect() as c:
        c.execute("SET LOCAL lock_timeout='10s'")
        c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',
                  (f'km-report-write:{document_id}:{version}',))
        yield


def ready(references):
    if not isinstance(references,dict) or not STORES <= references.keys() or not all(isinstance(references[k],dict) for k in STORES):return False
    ts=references['Timescale']
    ts_ok=((ts.get('table')=='km_test.test_run' and bool(ts.get('testRunId'))) or
           (ts.get('status')=='generic_non_registered_template' and ts.get('rows')==0))
    return (isinstance(references['Storage'].get('artifact'),str) and bool(references['Storage']['artifact'])
            and type(references['Qdrant'].get('pointCount')) is int and references['Qdrant']['pointCount']>0
            and bool(references['Qdrant'].get('indexId')) and bool(references['Neo4j'].get('entityIds'))
            and ts_ok)


class ReportPublication:
    def __init__(self, connect): self.connect = connect

    def compilation(self, ref):
        """A visibility generation, not source authorization. No positive cache."""
        try:
            with self.connect() as c:
                candidates=compilation_bindings(c,ref)
                active=[(b,compile_checkpoint(c,b,COMPILE_ACTIVE)) for b in candidates]
                active=[(b,v) for b,v in active if v is not None]
            if not active:return None
            if len(active)!=1 or len(candidates)!=1:raise AccessDenied('KM_COMPILE_SOURCE_AMBIGUOUS')
            binding,value=active[0]
            if not compile_ready(value) or value.get('source_digest')!=binding[3]:
                raise AccessDenied('KM_COMPILE_PUBLICATION_UNAVAILABLE')
            return value['revision']
        except AccessDenied:raise
        except Exception:raise AccessDenied('KM_COMPILE_PUBLICATION_UNAVAILABLE') from None

    def current(self, ref):
        try:
            with self.connect() as c:
                if c.execute("SELECT 1 FROM km_csit_tombstones WHERE source_type='TestReport' AND source_key LIKE %s LIMIT 1",
                             (f'{ref.document_id}:{ref.version}:%',)).fetchone():
                    raise AccessDenied('KM_REPORT_VERSION_RETIRED')
                rows = c.execute("""SELECT event_id,status,index_state,storage_references,document_id,version
                    FROM km_csit_v2_jobs WHERE source_type='TestReport' AND
                    ((document_id=%s AND version=%s) OR
                     (status='Completed' AND request_payload->'supersedes'->>'oldDocumentId'=%s
                      AND request_payload->'supersedes'->>'oldVersion'=%s)) LIMIT 100""",
                    (ref.document_id,ref.version,ref.document_id,str(ref.version))).fetchall()
            if len(rows)>=100: raise AccessDenied('KM_REPORT_PUBLICATION_UNAVAILABLE')
            own=[]
            for row in rows:
                if isinstance(row,dict): event,status,state,refs,did,version=(row[k] for k in ('event_id','status','index_state','storage_references','document_id','version'))
                else: event,status,state,refs,did,version=row
                if str(did)!=ref.document_id or version!=ref.version:
                    raise AccessDenied('KM_REPORT_VERSION_RETIRED')
                own.append((event,status,state,refs))
            if not own:return 'v1'
            published=[r for r in own if r[1]=='Completed' and r[2]=='Active' and ready(r[3])]
            if len(published)!=1:raise AccessDenied('KM_REPORT_NOT_PUBLISHED')
            return str(published[0][0])
        except AccessDenied:raise
        except Exception:raise AccessDenied('KM_REPORT_PUBLICATION_UNAVAILABLE') from None


def publish_predecessor(c, job, references):
    """Called inside finish_job's lease/tombstone/outbox transaction.

    Lock both identities in stable order, then compare the exact predecessor.
    Concurrent successors cannot both commit; failed staging never retires it.
    """
    if not ready(references):raise IntegrationError('REPORT_STORES_INCOMPLETE','Report stores are not all durable')
    old=job['request_payload'].get('supersedes')
    if not old:raise IntegrationError('REPORT_PREDECESSOR_REQUIRED','Report replacement requires its predecessor')
    if str(job['document_id'])==old['oldDocumentId'] and job['version']<=old['oldVersion']:
        raise IntegrationError('STALE_REPORT_VERSION','Replacement must advance the document version')
    for key in sorted({str(job['document_id'])+':'+str(job['version']),old['oldDocumentId']+':'+str(old['oldVersion'])}):
        c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',('km-report:'+key,))
    if c.execute("""SELECT 1 FROM km_csit_v2_jobs WHERE source_type='TestReport' AND status='Completed'
        AND event_id<>%s AND (request_payload->'supersedes'->>'oldDocumentId'=%s
        AND request_payload->'supersedes'->>'oldVersion'=%s OR document_id=%s AND version=%s) LIMIT 1""",
        (job['event_id'],old['oldDocumentId'],str(old['oldVersion']),str(job['document_id']),job['version'])).fetchone():
        raise IntegrationError('REPORT_REPLACEMENT_CONFLICT','A replacement has already been published')
    prior=c.execute("""SELECT expected_sha256 AS digest FROM km_csit_v2_jobs
        WHERE source_type='TestReport' AND document_id=%s AND version=%s AND status='Completed' AND index_state='Active'
        UNION ALL SELECT content_sha256 AS digest FROM km_csit_ingestion_jobs
        WHERE document_id=%s AND version=%s AND status='Completed'""",
        (old['oldDocumentId'],old['oldVersion'],old['oldDocumentId'],old['oldVersion'])).fetchall()
    hashes=[r['digest'] if isinstance(r,dict) else r[0] for r in prior]
    if hashes != [old['oldSha256']]:raise IntegrationError('REPORT_PREDECESSOR_MISMATCH','The exact completed predecessor is unavailable')
    # A deletion that won before completion cannot be resurrected.
    if c.execute("SELECT 1 FROM km_csit_tombstones WHERE source_type='TestReport' AND source_key LIKE %s LIMIT 1",
        (f"{old['oldDocumentId']}:{old['oldVersion']}:%",)).fetchone():
        raise IntegrationError('DOCUMENT_DELETED','The predecessor was deleted')
    c.execute("""UPDATE km_csit_v2_jobs SET index_state='Superseded',superseded_at=clock_timestamp()
        WHERE source_type='TestReport' AND document_id=%s AND version=%s AND expected_sha256=%s AND status='Completed'""",
        (old['oldDocumentId'],old['oldVersion'],old['oldSha256']))
