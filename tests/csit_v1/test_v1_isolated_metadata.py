"""v1 獨立 metadata DB 不要求 Control 表；既有 UUID／冪等與預算不變。"""
from pathlib import Path
import uuid
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from src.csit_integration_v1.repository import Repository
from src.csit_integration_v1.models import IngestionRequest
from src.csit_integration_v1.errors import IntegrationError


def test_claim_retry_and_uuid_replay_without_control_tables(db_url,payload):
    schemas=['v1_meta_'+uuid.uuid4().hex for _ in range(2)]
    jobs=[]
    try:
        for schema in schemas:
            with psycopg.connect(db_url) as c:c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
            dsn=make_conninfo(db_url,options='-c search_path='+schema)
            with psycopg.connect(dsn) as c:
                for name in ['20261007_csit_integration_v1.sql','20261014_csit_integration_v1_nullable_lineage.sql']:
                    c.execute(Path('migrations',name).read_text())
                assert c.execute("SELECT to_regclass('km_audit_events'),to_regclass('km_users')").fetchone()==(None,None)
            repo=Repository(dsn);request=IngestionRequest(**payload);first=repo.submit(request)
            assert repo.submit(request)['job_id']==first['job_id']
            assert uuid.UUID(str(first['job_id'])).version==4
            jobs.append(first['job_id']);claimed=repo.claim('synthetic-worker',60)
            assert claimed['job_id']==first['job_id'] and claimed['_resume_attempt_base']==0
            repo.fail(claimed,IntegrationError('SYNTHETIC_TRANSIENT','Synthetic transient',True),(0,))
            retry=repo.claim('synthetic-worker',60)
            assert retry['attempt_count']==2 and retry['_resume_attempt_base']==0
        assert len(set(jobs))==2
    finally:
        with psycopg.connect(db_url) as c:
            for schema in schemas:c.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
