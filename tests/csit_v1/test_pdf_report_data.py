"""合成 PDF 經實際 Parser／四庫 writer；來源下載與編碼器為隔離 fixture。"""
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import uuid

import psycopg
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance

from src.csit_integration_v1.models import IngestionRequest
from src.csit_integration_v1.pipeline import Pipeline, stable_id
from src.csit_integration_v1.worker import Worker
from src.csit_integration_v1.writers import StorageWriter, QdrantWriter, Neo4jWriter, TimescaleWriter
from src.csit_integration_v1.pdf_projection import PdfReportWriter


def pdf_bytes(lines):
    escaped=[line.replace('\\','\\\\').replace('(','\\(').replace(')','\\)') for line in lines]
    stream=('BT /F1 8 Tf 10 760 Td '+''.join('('+line+') Tj 0 -18 Td ' for line in escaped)+'ET').encode('ascii')
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
             b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1200 800] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
             b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
    raw=b'%PDF-1.4\n';offsets=[]
    for i,body in enumerate(objects,1):
        offsets.append(len(raw));raw+=str(i).encode()+b' 0 obj\n'+body+b'\nendobj\n'
    xref=len(raw);raw+=b'xref\n0 6\n0000000000 65535 f \n'
    raw+=b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets)
    return raw+b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+str(xref).encode()+b'\n%%EOF\n'


def test_real_pdf_parsing_reaches_metadata_vector_graph_and_numeric(repo,settings,payload,tmp_path):
    from urllib.parse import urlsplit
    # Refuse accidental reuse against other hosts, even with a supplied DSN.
    assert urlsplit(os.environ['TEST_TIMESCALE_URL']).hostname=='dev_timescaledb'
    assert urlsplit(os.environ['TEST_NEO4J_URI']).hostname=='dev_neo4j'
    assert urlsplit(os.environ['QDRANT_URL']).hostname=='dev_qdrant'
    source=pdf_bytes(['Report Code: GENERIC-19 | Owning Department: Untrusted',
        'Equipment: SYNTH-EQUIPMENT-19 (Model) | DUT: SYNTH-DUT-19',
        'Test Item 1: DL Throughput | Measured: 912.7 Mbps | Limit: >= 800.0 Mbps | Result: PASS',
        'Test Item 2: TX EVM | Measured: -31.4 dB | Limit: <= -35.0 dB | Result: FAIL',
        'Root Cause Analysis: SYNTHETIC_GENERIC_ISSUE', 'Overall Verdict: FAIL | Failure Count: 1'])
    payload.update(version=1,document=dict(fileName='generic-report.pdf',contentType='application/pdf',sizeBytes=len(source)))
    did=payload['documentId'];s=replace(settings,testreport_ingestion_enabled=True,testreport_document_ids=(did,))
    class Download:
        def download(self,job,path):
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(source)
            return hashlib.sha256(source).hexdigest()
    collection='dev_iso_pdf_'+uuid.uuid4().hex
    client=QdrantClient(url=os.environ['QDRANT_URL'],api_key=os.environ['QDRANT_API_KEY'])
    client.create_collection(collection,vectors_config=VectorParams(size=3,distance=Distance.COSINE))
    driver=GraphDatabase.driver(os.environ['TEST_NEO4J_URI'],auth=None)
    numeric=os.environ['TEST_TIMESCALE_URL'];lineage_id=stable_id('CSIT',did,1)
    try:
        with driver.session() as session:
            for statement in Path('migrations/20261007_csit_graph_v1.cypher').read_text().split(';'):
                if statement.strip():session.run(statement).consume()
        with psycopg.connect(numeric,autocommit=True) as c:
            for path in ['migrations/20261007_csit_numeric_v1.sql','src/report_numeric/schema.sql','migrations/20261203_csit_pdf_report_projection.sql']:
                c.execute(Path(path).read_text())
        writers={'storage':StorageWriter(s.storage_root),'qdrant':QdrantWriter(client,collection,lambda texts:[[1.,0.,0.] for _ in texts],1200),
                 'neo4j':Neo4jWriter(driver,'neo4j'),'timescale':TimescaleWriter(lambda:psycopg.connect(numeric)),
                 'report_package':PdfReportWriter(lambda:psycopg.connect(numeric,autocommit=True))}
        job=repo.submit(IngestionRequest(**payload))
        assert Worker(s,repo,Download(),Pipeline(s,repo,Download(),writers)).process_one()
        finished=repo.get(job['job_id']);assert finished['status']=='Completed',finished['last_error_code']
        with psycopg.connect(numeric) as c:
            rows=c.execute('SELECT metric,value,unit FROM km_csit_numeric_points WHERE document_id=%s AND version=1 ORDER BY metric',(did,)).fetchall()
            assert rows==[('evm',-31.4,'dB'),('fail_count',1.,'count'),('throughput',912.7,'Mbps')]
            assert c.execute('SELECT count(*) FROM km_test.test_measurement m JOIN km_test.test_run r USING(test_run_id) WHERE r.csit_id=%s',(did,)).fetchone()[0]==3
        with driver.session(default_access_mode='READ') as session:
            count=session.run('MATCH (n:CsitKnowledgeEntity {sourceVersion:$source}) RETURN count(n) AS n',source=lineage_id).single()['n']
            assert count==6
        points,_=client.scroll(collection,limit=10)
        assert points and all(p.payload['source_type']=='TestReport' and p.payload['document_id']==did for p in points)
    finally:
        client.delete_collection(collection);client.close()
        with driver.session() as session:session.run('MATCH (n {sourceVersion:$source}) DETACH DELETE n',source=lineage_id).consume()
        driver.close()
        with psycopg.connect(numeric) as c:
            c.execute('DELETE FROM km_csit_numeric_points WHERE document_id=%s AND version=1',(did,))
            c.execute('DELETE FROM km_test.report_package WHERE document_id=%s',(did,))
            c.execute('DELETE FROM km_test.test_run WHERE csit_id=%s',(did,))
