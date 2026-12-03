"""隔離真實 SQL／API：PDF 投影先依權威範圍過濾，再取值及計算。"""
from contextlib import contextmanager
import json,os,uuid
from pathlib import Path
import psycopg
import pytest
from fastapi import FastAPI,Request
from fastapi.testclient import TestClient
from src.csit_access import ResourceRef,policy_hash
from src.knowledge_access import knowledge_scope
from src.csit_integration_v1.pipeline import Extraction
from src.csit_integration_v1.pdf_projection import package
from src.report_numeric.timescale import write_package
from src.web_api.rca_routes import create_router
from test_authority import policy,subject,fixture_context


def test_pdf_benchmark_detail_and_revocation_use_same_source_scope():
    dsn=os.environ['TEST_TIMESCALE_URL']
    from psycopg.conninfo import conninfo_to_dict
    assert conninfo_to_dict(dsn)['dbname']=='km_dev_iso_test'
    refs={d:ResourceRef(str(uuid.uuid4()),1,'TestReport') for d in ['CSIT','RD-A','RD-B']}
    policies={(r.document_id,1,'TestReport'):policy(r,owningDepartment=d) for d,r in refs.items()}
    run_ids={d:'CSIT:'+r.document_id+':v1' for d,r in refs.items()}
    try:
        with psycopg.connect(dsn,autocommit=True) as c:
            for _ in range(2):
                c.execute(Path('src/report_numeric/schema.sql').read_text())
                c.execute(Path('migrations/20261203_csit_pdf_report_projection.sql').read_text())
            for department,value in [('CSIT',110.),('RD-A',220.),('RD-B',330.)]:
                ref=refs[department]
                text=(f'Report Code: FIXTURE | Owning Department: Untrusted\nEquipment: FIXTURE-EQUIPMENT (Model) | DUT: DUT-{department}\n'
                    f'Test Item 1: 6GHz 320MHz DL Throughput | Measured: {value} Mbps | Limit: >= 100.0 Mbps | Result: PASS\n'
                    f'Test Item 2: TX EVM | Measured: -40.0 dB | Limit: <= -35.0 dB | Result: PASS\n'
                    f'Root Cause Analysis: RCA_FIXTURE_{department}\nOverall Verdict: PASS | Failure Count: 0 | Benchmark Tag: BM_FIXTURE_{department}')
                job=dict(document_id=ref.document_id,version=1,file_name='fixture.pdf',content_sha256=uuid.uuid4().hex*2,
                         request_payload={'committedAt':'2026-12-03T00:00:00Z'})
                pkg=package(Extraction(text=text),job,policies[(ref.document_id,1,'TestReport')])
                write_package(c,pkg,accept_source_errors=False,provision_schema=False)
                assert write_package(c,pkg,accept_source_errors=False,provision_schema=False)['status']=='unchanged'

        def connect():return psycopg.connect(dsn,options='-c default_transaction_read_only=on')
        for department,roles in [('CSIT','CsitStaff'),('CSIT','CsitStaff Admin'),('RD-A','RdApplicant'),('RD-B','RdApplicant')]:
            context,authority=fixture_context(subject(department,roles),policies)
            app=FastAPI()
            @app.middleware('http')
            async def identity(request,call_next):
                request.state.km_identity={'sub':'fixture','instance_id':'dev'}
                with knowledge_scope(context):return await call_next(request)
            app.include_router(create_router(connect=connect,tasks=object()))
            try:
                with TestClient(app) as client:
                    rows=client.get('/api/rca/v1/benchmark',params={'apparatus_id':'FIXTURE-EQUIPMENT'}).json()['rows']
                    assert rows and {r['document_id'] for r in rows}=={refs[department].document_id}
                    for d,rid in run_ids.items():
                        response=client.get('/api/rca/v1/runs/'+rid)
                        assert response.status_code==(200 if d==department else 404)
                        if d==department:assert 'RCA_FIXTURE_'+d in json.dumps(response.json())
                    key=(refs[department].document_id,1,'TestReport');previous=policies[key]
                    policies[key]=policy(refs[department],owningDepartment=department,permissionVersion=2,isRevoked=True,effectiveStatus='Revoked')
                    try:
                        assert client.get('/api/rca/v1/benchmark',params={'apparatus_id':'FIXTURE-EQUIPMENT'}).json()['rows']==[]
                        assert client.get('/api/rca/v1/runs/'+run_ids[department]).status_code==404
                    finally:policies[key]=previous
            finally:authority.close()
    finally:
        with psycopg.connect(dsn) as c:
            c.execute('DELETE FROM km_test.report_package WHERE test_run_id=ANY(%s)',(list(run_ids.values()),))
            c.execute('DELETE FROM km_test.test_run WHERE test_run_id=ANY(%s)',(list(run_ids.values()),))
