"""Version-isolated TestReport staging using the existing parsers and stores."""
from copy import deepcopy
from pathlib import Path
from .errors import IntegrationError
from .pipeline import Entity, Relation, stable_id


def prepare(path, extraction, job, policy):
    """No model-derived numbers, imported permissions, or filename identities."""
    did=str(job['document_id']);version=int(job['version']);ref=did+':v'+str(version)
    if not policy or policy['documentId']!=did or policy['version']!=version or policy['sourceType']!='TestReport':
        raise IntegrationError('REPORT_POLICY_INVALID','Exact authoritative report policy required')
    source_policy={'source_system':'CSIT','approval_status':'approved','approval_basis':'csit','publish_status':'published',
                   'visibility':'department','owner_department':policy['owningDepartment'],
                   'access_roles':[],'access_departments':[policy['owningDepartment']]}
    suffix=Path(job['original_file_name']).suffix.lower()
    if suffix=='.pdf':
        from .pdf_projection import package
        bridge={**job,'file_name':job['original_file_name'],'content_sha256':job['expected_sha256'],
                'request_payload':{'committedAt':job['request_payload']['occurredAt']}}
        pkg=package(extraction,bridge,policy)
        from .pdf_report import labeled_pdf_report
        typed=labeled_pdf_report(extraction,bridge)
    elif suffix=='.xlsx':
        from src.report_numeric.parser import classify_or_none, parse_report
        if classify_or_none(job['original_file_name'],path) is None:
            raise IntegrationError('REPORT_TEMPLATE_UNSUPPORTED','No registered numeric parser for this report')
        try:
            pkg=parse_report(path,{'csit_id':did,'source_record_id':ref,'policy':source_policy},source_name=job['original_file_name'])
        except Exception:raise IntegrationError('REPORT_PARSER_REJECTED','Registered report parser rejected the workbook') from None
        entities=[Entity(key='report',kind='TestReport',name=pkg['document'].get('title') or job['original_file_name'])]
        relations=[]
        for key,kind,value in [('dut','DUT',pkg['test_run'].get('dut_model')),
                               ('firmware','Firmware',pkg['test_run'].get('firmware_version'))]:
            if value:
                entities.append(Entity(key=key,kind=kind,name=str(value)[:1024]))
                relations.append(Relation(source='report',target=key,kind='TESTS' if key=='dut' else 'USES'))
        for i,result in enumerate(pkg['results']):
            key='item:'+str(i)
            entities.append(Entity(key=key,kind='TestItem',name=str(result.get('item_label') or result['test_case_id'])[:1024]))
            relations.append(Relation(source='report',target=key,kind='HAS_TEST_ITEM'))
        typed=extraction.model_copy(update={'entities':entities,'relations':relations})
    else:raise IntegrationError('REPORT_TEMPLATE_UNSUPPORTED','Replacement requires a registered PDF or workbook numeric parser')
    pkg=deepcopy(pkg)
    if not pkg['measurements'] and not pkg['results']:
        raise IntegrationError('REPORT_STRUCTURED_DATA_EMPTY','The registered template produced no measurements or test results')
    if pkg['source']['checksum']!='sha256:'+job['expected_sha256']:
        raise IntegrationError('SHA256_MISMATCH','Parsed report does not match the verified source')
    # Header/report number and filename may be unchanged across CSIT versions.
    # They are display data, never keys allowed to overwrite the predecessor.
    pkg['document'].update(document_id='CSIT:'+did,document_version=str(version))
    pkg['test_run'].update(test_run_id='CSIT:'+ref,csit_id=did,source_record_id=ref,id_basis='csit')
    pkg['package_id']='PKG-'+stable_id('CSIT',did,version,job['expected_sha256'])
    pkg['policy']=source_policy
    lineage={'sourceSystem':'CSIT','documentId':did,'version':version,'sourceType':'TestReport',
             'sourceEntityId':str(job['source_entity_id'])}
    return pkg,typed,lineage


class ReportStores:
    def __init__(self, connect, graph):self.connect,self.graph=connect,graph

    def numeric(self, pkg):
        from src.report_numeric.timescale import write_package, ConflictError
        try:
            with self.connect() as c:
                result=write_package(c,pkg,accept_source_errors=True,provision_schema=False,allow_csit_replace=False)
        except ConflictError:raise IntegrationError('REPORT_REJECTED','Numeric source version conflicts with stored content') from None
        return {**result,'testRunId':pkg['test_run']['test_run_id'],'table':'km_test.test_run'}

    def discard(self, job):
        """A deletion won during staging. Remove only this exact new source."""
        ref=str(job['document_id'])+':v'+str(job['version'])
        with self.connect() as c:
            c.execute('DELETE FROM km_test.report_package WHERE test_run_id=%s',('CSIT:'+ref,))
            c.execute('DELETE FROM km_test.test_run WHERE source_record_id=%s AND test_run_id=%s',(ref,'CSIT:'+ref))
        with self.graph.driver.session(database=self.graph.database) as session:
            session.execute_write(lambda tx:tx.run('MATCH (n) WHERE n.sourceVersion=$source DETACH DELETE n',
                source=stable_id('CSIT',str(job['document_id']),job['version'])).consume())

    def retire(self, old):
        ref=str(old['oldDocumentId'])+':v'+str(old['oldVersion'])
        with self.connect() as c:
            c.execute("UPDATE km_test.test_run SET publish_status='superseded' WHERE source_record_id=%s",(ref,))
        source=stable_id('CSIT',str(old['oldDocumentId']),old['oldVersion'])
        def retire(tx):
            tx.run("MATCH (n) WHERE n.sourceVersion=$source SET n.index_state='Superseded'",source=source).consume()
            tx.run("MATCH (d:Document) WHERE d.source_record_id=$ref SET d.is_current=false,d.publish_status='superseded'",ref=ref).consume()
        with self.graph.driver.session(database=self.graph.database) as session:session.execute_write(retire)
