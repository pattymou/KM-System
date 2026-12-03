"""Deterministic labeled PDF measurements; no inferred values or source ACL."""
from datetime import datetime
import math
import re
from .errors import IntegrationError
from .pipeline import Entity, Extraction, Metric, Relation

NUMBER=r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)'
ITEM=re.compile(r'Test Item (\d+):\s*([^|\n]+)\|\s*Measured:\s*('+NUMBER+r')\s+(Mbps|dBc|dBm|dB)\s*\|\s*Limit:\s*(>=|<=|>|<|=)\s*('+NUMBER+r')\s+(Mbps|dBc|dBm|dB)\s*\|\s*Result:\s*(PASS|FAIL)')
METRICS=((r'\bThroughput\b','throughput','Mbps'),(r'\bEVM\b','evm','dB'),
         (r'\bACLR\b','aclr','dBc'),(r'\bRX Sensitivity\b','rx_sensitivity','dBm'),
         (r'\bOTA Isolation\b','ota_isolation','dB'))


def labeled_pdf_report(extraction, job):
    text=extraction.text
    # This controlled pilot must not finish a report without structured data.
    if not re.search(r'Report Code:\s*[^|\n]+\|',text) or 'Test Item ' not in text:
        raise IntegrationError('PDF_REPORT_TEMPLATE_UNSUPPORTED','Labeled PDF report template required for this pilot')
    try:
        items=list(ITEM.finditer(text))
        if not items or len(items)!=len(re.findall(r'Test Item \d+:',text)):raise ValueError()
        if len({m[1] for m in items})!=len(items):raise ValueError()
        committed=datetime.fromisoformat(job['request_payload']['committedAt'].replace('Z','+00:00'))
        if committed.tzinfo is None:raise ValueError()
        metrics=[];entities=[Entity(key='report',kind='TestReport',name=str(job['document_id']))];relations=[]
        failures=0
        for m in items:
            index,label,value,unit,operator,limit,limit_unit,result=m.groups()
            value,limit=float(value),float(limit)
            kinds=[(name,u) for pattern,name,u in METRICS if re.search(pattern,label,re.I)]
            if len(kinds)!=1 or kinds[0][1]!=unit or limit_unit!=unit or not all(map(math.isfinite,(value,limit))):raise ValueError()
            passed={'>=':value>=limit,'<=':value<=limit,'>':value>limit,'<':value<limit,'=':value==limit}[operator]
            if passed!=(result=='PASS'):raise ValueError()
            failures+=int(result=='FAIL')
            # Source commit time is preserved; this is not an invented test date.
            metrics.append(Metric(key='item:'+index,timestamp=committed,metric=kinds[0][0],value=value,unit=unit))
            key='item:'+index
            entities.append(Entity(key=key,kind='TestItem',name=label.strip()+' | Result: '+result))
            relations.append(Relation(source='report',target=key,kind='HAS_TEST_ITEM'))
        summary=re.search(r'Overall Verdict:\s*(PASS|FAIL)\s*\|\s*Failure Count:\s*(\d+)',text)
        if not summary or int(summary[2])!=failures or (summary[1]=='PASS')!=(failures==0):raise ValueError()
        metrics.append(Metric(key='summary:failures',timestamp=committed,metric='fail_count',value=int(summary[2]),unit='count'))
        equipment=re.search(r'Equipment:\s*([^|\n]+)\|\s*DUT:\s*([^\n]+)',text)
        if not equipment:raise ValueError()
        for key,kind,name in [('equipment','Device',equipment[1].strip()),('dut','DUT',equipment[2].strip())]:
            entities.append(Entity(key=key,kind=kind,name=name));relations.append(Relation(source='report',target=key,kind='USES' if key=='equipment' else 'TESTS'))
        for label,kind in [('Root Cause Analysis','RootCause'),('Benchmark Tag','Benchmark')]:
            match=re.search(re.escape(label)+r':\s*([^\n]+)',text)
            if match:
                key=kind.lower();entities.append(Entity(key=key,kind=kind,name=match[1].strip()))
                relations.append(Relation(source='report',target=key,kind='HAS_'+kind.upper()))
        return Extraction(text=text,tables=extraction.tables,metrics=metrics,entities=entities,relations=relations)
    except (KeyError,ValueError,TypeError,OverflowError):
        raise IntegrationError('PDF_REPORT_SCHEMA_INVALID','Labeled PDF report has ambiguous or inconsistent measurements') from None
