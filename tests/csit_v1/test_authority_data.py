"""真實 DEV PostgreSQL／Neo4j 的合成 ACL 邊界；非 CSIT 真實 E2E。"""
import copy,json,os,uuid
import pytest,psycopg
from psycopg.rows import dict_row
from src.csit_access import PolicyFence,ResourceRef
from src.knowledge_access import AccessDenied,knowledge_scope
from src.knowledge_sources import numeric_scope,graph_results
from test_authority import policy,subject,fixture_context


def test_persistent_policy_fence_and_out_of_order_events(db_url):
    from src.csit_integration_v1.access_policy import observe_event_policy
    value=policy()
    fence=PolicyFence(lambda:psycopg.connect(db_url))
    fence.observe(value);fence.observe(value)
    newer=policy(ResourceRef(value['documentId'],1,value['sourceType'],value['sourceEntityId']),permissionVersion=2,isRevoked=True,effectiveStatus='Revoked')
    fence.observe(newer)
    with pytest.raises(AccessDenied):fence.observe(value)
    conflict=copy.deepcopy(newer);conflict['policyHash']='0'*64
    with pytest.raises(AccessDenied):fence.observe(conflict)
    with psycopg.connect(db_url,row_factory=dict_row) as c:
        observe_event_policy(c,{'accessPolicy':value})
        row=c.execute('SELECT permission_version,policy_hash FROM km_csit_access_policy_fences WHERE document_id=%s',(value['documentId'],)).fetchone()
        assert row['permission_version']==2 and row['policy_hash']==newer['policyHash']


@pytest.mark.parametrize('department,roles,expected',[('RD-A','RdApplicant',10),('RD-B','RdApplicant',900),('CSIT','CsitStaff Admin',50)])
def test_actual_sql_aggregation_filters_before_calculation_or_llm(db_url,department,roles,expected):
    from src.report_numeric.query import _rows
    refs={dept:ResourceRef(str(uuid.uuid4()),1,'TestReport') for dept in ('RD-A','RD-B','CSIT')}
    policies={(r.document_id,1,'TestReport'):policy(r,owningDepartment=dept,approvedGrants={'sharedTechnicalApproved':False,'accounts':['synthetic'],'departments':['RD-A','RD-B','CSIT']}) for dept,r in refs.items()}
    context,client=fixture_context(subject(department,roles),policies)
    try:
        with psycopg.connect(db_url) as c:
            c.execute('CREATE TEMP TABLE test_run(test_run_id text,csit_id uuid,source_record_id text,document_version int,access_roles text[])')
            c.execute('CREATE TEMP TABLE test_measurement(test_run_id text,metric_name text,value numeric)')
            for dept,number in [('RD-A',10),('RD-B',900),('CSIT',50)]:
                ref=refs[dept]
                c.execute('INSERT INTO test_run VALUES(%s,%s,%s,1,ARRAY[\'legacy-role\'])',(dept,ref.document_id,ref.document_id+':v1'))
                c.execute('INSERT INTO test_measurement VALUES(%s,\'throughput\',%s)',(dept,number))
            class OwnedSchema:
                def execute(self,statement,params=None):
                    # The production SQL and bound values remain unchanged; only
                    # its schema points at this session's owned TEMP tables.
                    return c.execute(statement.replace('km_test.','pg_temp.'),params)
            query='SELECT sum(m.value) AS total FROM km_test.test_measurement m JOIN km_test.test_run r USING(test_run_id) WHERE r.access_roles && %(roles)s'
            with knowledge_scope(context):
                rows=_rows(OwnedSchema(),query,{'roles':['untrusted-requested-role']})
                assert rows[0]['total']==expected
                captured=[]
                def llm(messages):captured.extend(messages)
                context.revalidate();llm([{'role':'user','content':json.dumps(rows,default=str)}])
                assert str(expected) in captured[0]['content']
                for forbidden in {10,900,50}-{expected}:assert str(forbidden) not in captured[0]['content']
                # A new source decision, not an old numeric pack, is mandatory.
                for k in policies:policies[k]={**policies[k],'isRevoked':True,'effectiveStatus':'Revoked'}
                # Recompute formally hashed revoked responses.
                from src.csit_access import policy_hash
                for v in policies.values():v['policyHash']=policy_hash(v)
                with pytest.raises(AccessDenied):context.revalidate()
    finally:client.close()


@pytest.mark.skipif(os.getenv('KM_PHASE1_LIVE_SYNTHETIC')!='true',reason='需要隔離 DEV 合成寫入授權')
def test_real_graph_all_sources_and_revocation():
    from urllib.parse import urlsplit
    from neo4j import GraphDatabase
    from src.csit_integration_v1.pipeline import stable_id
    assert os.getenv('KM_ENV')=='dev_isolated' and urlsplit(os.environ['NEO4J_URI']).hostname=='dev_neo4j'
    refs={dept:ResourceRef(str(uuid.uuid4()),1,'TestReport') for dept in ('RD-A','RD-B')}
    policies={(r.document_id,1,'TestReport'):policy(r,owningDepartment=dept) for dept,r in refs.items()}
    context,client=fixture_context(subject('RD-A'),policies)
    prefix='acl-fixture-'+uuid.uuid4().hex
    with GraphDatabase.driver(os.environ['NEO4J_URI'],auth=('neo4j',os.environ['NEO4J_PASSWORD'])) as driver:
        class Graph:
            def query(self,q,params=None):
                with driver.session(default_access_mode='READ') as s:return [dict(r) for r in s.run(q,params or {})]
        try:
            with driver.session() as s:
                for dept,ref in refs.items():
                    lineage=json.dumps(dict(sourceSystem='CSIT',documentId=ref.document_id,version=1))
                    s.run('CREATE (a:CsitKnowledgeEntity {fixture:$f,name:$name,kind:"Device",sourceVersion:$sv,lineage:$lineage})-[:CSIT_RELATION_SOURCE]->(r:CsitKnowledgeRelation {fixture:$f,kind:"HAS",sourceVersion:$sv,lineage:$lineage})-[:CSIT_RELATION_TARGET]->(b:CsitKnowledgeEntity {fixture:$f,name:$target,kind:"Technical",sourceVersion:$sv,lineage:$lineage})',f=prefix,name=prefix+' '+dept,target='SENTINEL_'+dept,sv=stable_id('CSIT',ref.document_id,1),lineage=lineage).consume()
            with knowledge_scope(context):
                rows=graph_results(Graph(),prefix)
                assert 'SENTINEL_RD-A' in json.dumps(rows) and 'SENTINEL_RD-B' not in json.dumps(rows)
        finally:
            with driver.session() as s:s.run('MATCH (n {fixture:$f}) DETACH DELETE n',f=prefix).consume()
            client.close()
