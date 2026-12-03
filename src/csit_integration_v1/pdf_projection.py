"""Labeled PDF projection into the existing source-scoped report query model."""
import re
from .pdf_report import ITEM, labeled_pdf_report
from .errors import IntegrationError


def package(extraction,job,policy):
    # Re-validate cached typed artifacts before projecting any measurements.
    parsed=labeled_pdf_report(extraction,job)
    did=str(job['document_id']);version=int(job['version']);text=parsed.text
    if (policy['documentId']!=did or policy['version']!=version or policy['sourceType']!='TestReport'
        or policy['accessScope']!='DepartmentExclusive' or not policy['owningDepartment']):
        raise IntegrationError('PDF_REPORT_POLICY_INVALID','Source-authoritative TestReport department required')
    ref=did+':v'+str(version);rid='CSIT:'+ref
    equipment=re.search(r'Equipment:\s*([^|\n]+)\|\s*DUT:\s*([^\n]+)',text)
    dut=equipment[2].strip();device=equipment[1].split(' (',1)[0].strip()
    title=re.search(r'Report Code:\s*([^|\n]+)',text)[1].strip()
    run={'test_run_id':rid,'id_basis':'csit','csit_id':did,'source_record_id':ref,
         'product_id':dut,'product_id_basis':'derived','dut_model':dut,'npi_stage':None,
         'firmware_id':None,'firmware_version':None,'hardware_version':None,'chipset_vendor':None,
         'ethernet_type':None,'test_date':None,'overall_result':'fail' if parsed.metrics[-1].value else 'pass'}
    request=job['request_payload']
    for key,prefix in [('project','project'),('case','case'),('task','task')]:
        source=request.get(key) or {}
        run[prefix+('_id' if key=='project' else '_code')]=source.get('number')
        run[prefix+'_name']=source.get('name')
    measurements=[];results=[]
    for match,metric in zip(ITEM.finditer(text),parsed.metrics):
        index,label,_value,_unit,_op,limit,unit,result=match.groups()
        location={'source_sheet':'PDF','source_cell_range':'text-line:'+str(text[:match.start()].count('\n')+1)}
        band=re.search(r'\b(2\.4GHz|5GHz|6GHz|n\d+)\b',label)
        bandwidth=re.search(r'\b(\d+)MHz\b',label)
        direction=re.search(r'\b(DL|UL)\b',label)
        dims={'band':band[1] if band else None,'bandwidth_mhz':int(bandwidth[1]) if bandwidth else None,
              'direction':direction[1].lower() if direction else None}
        case='PDF:item:'+index
        measurements.append(dict(test_case_id=case,test_case_name=label.strip(),metric_name=metric.metric,
            value=metric.value,unit=metric.unit,value_basis='measured',**dims,**location))
        results.append(dict(test_case_id=case,item_label=label.strip(),result=result.lower(),result_basis='report',
            criteria_value=float(limit),criteria_unit=unit,criteria_basis='report',**dims,**location))
    summary=parsed.metrics[-1]
    summary_location={'source_sheet':'PDF','source_cell_range':'text-line:'+str(text[:text.index('Overall Verdict:')].count('\n')+1)}
    measurements.append(dict(test_case_id='PDF:summary',test_case_name='Failure Count',metric_name='fail_count',
        value=summary.value,unit='count',value_basis='reported_derived',**summary_location))
    evidence=[]
    for entity in parsed.entities:
        if entity.kind in {'RootCause','Benchmark'}:evidence.append({'kind':entity.kind,'text':entity.name})
    return {'schema_version':'1.0','package_id':'PKG-'+job['content_sha256'][:16]+'-'+did,
        'source':{'source_system':'CSIT','source_file_name':job['file_name'],'checksum':'sha256:'+job['content_sha256']},
        'document':{'document_id':did,'document_version':str(version),'title':title,'file_type':'pdf',
                    'report_type':'labeled_pdf','technology':'Unspecified','report_revision':None},
        'test_run':run,'dut':{'model':dut},'measurements':measurements,'results':results,'criteria':[],
        'conditions':[dict(name='apparatus_id',text=device,**summary_location)],
        'text_blocks':evidence,'quality':{'formula_errors':[],'issues':[],'source_text_evidence':evidence},
        'policy':{'source_system':'CSIT','approval_status':'approved','approval_basis':'csit','publish_status':'published',
                  'visibility':'department','owner_department':policy['owningDepartment'],'access_roles':[],
                  'access_departments':[policy['owningDepartment']]}}


class PdfReportWriter:
    def __init__(self,connect):self.connect=connect
    def write(self,extraction,lineage,job):
        from .access_policy import require_processing_policy
        from src.report_numeric.timescale import write_package
        policy=require_processing_policy(job,'TestReport')
        pkg=package(extraction,job,policy)
        with self.connect() as conn:
            result=write_package(conn,pkg,accept_source_errors=False,provision_schema=False)
        return {**result,'testRunId':pkg['test_run']['test_run_id'],'table':'km_test.test_run'}
