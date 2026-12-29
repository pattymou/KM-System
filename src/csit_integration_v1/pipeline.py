"""Typed extraction -> validation -> deterministic writers. No Agent storage tools."""
import csv,hashlib,json,math,zipfile,io,uuid,re
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from pydantic import BaseModel,ConfigDict,Field,field_validator
from .errors import IntegrationError

PARSER_VERSION="km-csit-parser-v1"
EXTRACTION_VERSION="km-csit-schema-v1"
FORMAT_MIME={
 ".txt":"text/plain",".csv":"text/csv",".pdf":"application/pdf",
 ".docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
 ".xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
def stable_id(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL,json.dumps(parts,ensure_ascii=False,separators=(",",":"))))
def lineage(job):
    p=job["request_payload"]
    return {k:p[k] for k in ("sourceSystem","project","case","task","documentId","version")}
def check_ooxml(path,required,settings):
    """Zip structure and expansion limits for an Office Open XML package."""
    try:
        with zipfile.ZipFile(path) as z:
            infos=z.infolist()
            if len(infos)>settings.zip_max_members or sum(x.file_size for x in infos)>settings.zip_max_expanded:
                raise IntegrationError("ARCHIVE_LIMIT_EXCEEDED","Archive expansion limits exceeded")
            for x in infos:
                if x.file_size/max(1,x.compress_size)>settings.zip_max_ratio:
                    raise IntegrationError("ARCHIVE_LIMIT_EXCEEDED","Archive compression ratio exceeded")
                if x.filename.startswith(("/","\\")) or ".." in x.filename.replace("\\","/").split("/"):
                    raise IntegrationError("UNSAFE_ARCHIVE","Archive member path unsafe")
            names=set(z.namelist())
            if required not in names or "[Content_Types].xml" not in names:
                raise IntegrationError("CORRUPT_DOCUMENT","Office document structure invalid")
    except (zipfile.BadZipFile,RuntimeError):
        raise IntegrationError("CORRUPT_DOCUMENT","Office archive invalid") from None

def validate_file(path,job,settings):
    suffix=Path(job["file_name"]).suffix.lower()
    if suffix not in FORMAT_MIME:raise IntegrationError("UNSUPPORTED_DOCUMENT_FORMAT","Document format unsupported")
    if job["content_type"]!=FORMAT_MIME[suffix]:raise IntegrationError("UNSUPPORTED_DOCUMENT_FORMAT","Extension and MIME type incompatible")
    if path.stat().st_size==0:raise IntegrationError("CORRUPT_DOCUMENT","Empty source document")
    with path.open("rb") as f:head=f.read(16)
    if head.startswith((b"MZ",b"\x7fELF")):raise IntegrationError("INVALID_FILE_SIGNATURE","Executable content rejected")
    if suffix==".pdf" and not head.startswith(b"%PDF-"):raise IntegrationError("INVALID_FILE_SIGNATURE","PDF signature invalid")
    if suffix in (".docx",".xlsx"):
        check_ooxml(path,"word/document.xml" if suffix==".docx" else "xl/workbook.xml",settings)
    return suffix

class Entity(BaseModel):
    model_config=ConfigDict(extra="forbid")
    key:str=Field(min_length=1,max_length=256)
    kind:str=Field(min_length=1,max_length=64)
    name:str=Field(min_length=1,max_length=1024)
    evidence:dict | None=None
class Relation(BaseModel):
    model_config=ConfigDict(extra="forbid")
    source:str
    target:str
    kind:str=Field(min_length=1,max_length=64)
    evidence:dict | None=None
class Metric(BaseModel):
    model_config=ConfigDict(extra="forbid")
    key:str
    timestamp:datetime
    metric:str=Field(min_length=1,max_length=128)
    value:float
    unit:str=Field(min_length=1,max_length=64)
    @field_validator("timestamp")
    @classmethod
    def tz(cls,v):
        if v.tzinfo is None:raise ValueError("timezone required")
        return v
    @field_validator("value")
    @classmethod
    def finite(cls,v):
        if not math.isfinite(v):raise ValueError("finite numeric value required")
        return v
class Extraction(BaseModel):
    model_config=ConfigDict(extra="forbid")
    text:str
    tables:list[dict[str,Any]]=[]
    entities:list[Entity]=[]
    relations:list[Relation]=[]
    metrics:list[Metric]=[]
    locations:list[dict]=[]
    intelligence:dict | None=None

class Parser:
    def __init__(self,settings=None):
        from .config import Settings
        self.settings=settings or Settings()
    def parse(self,path,suffix):
        try:
            if suffix in (".txt",".csv"):
                with path.open(encoding="utf-8-sig") as stream:text=stream.read(self.settings.max_text_chars+1)
                if len(text)>self.settings.max_text_chars:raise IntegrationError("PARSER_LIMIT_EXCEEDED","Text parser size limit exceeded")
                tables=[]
                if suffix==".csv":
                    rows=[];cells=0
                    for row in csv.reader(io.StringIO(text)):
                        cells+=len(row)
                        if cells>self.settings.max_table_cells:raise IntegrationError("PARSER_LIMIT_EXCEEDED","Table cell limit exceeded")
                        rows.append(row)
                    if rows:
                        tables=[{"name":"CSV","headers":rows[0],"rows":rows[1:],
                                 'cell_sources':[[{'row':ri+1,'column':ci+1} for ci,_ in enumerate(row)] for ri,row in enumerate(rows)],
                                 'location':{'format':'csv'}}]
                        from src.document_tables import render_tables
                        text,locations=render_tables(tables)
                        return Extraction(text=text,tables=tables,locations=locations)
                return Extraction(text=text,tables=tables)
            if suffix==".xlsx":
                from openpyxl import load_workbook
                from openpyxl.utils import get_column_letter
                from openpyxl.worksheet.cell_range import CellRange
                from xml.etree import ElementTree as ET
                import posixpath
                # Keep declared merges and physical cell references. Never fill
                # arbitrary blank cells from a neighbouring test condition.
                # The streaming reader omits merge metadata; read only those
                # declarations from the already validated OOXML package.
                merges={};ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
                with zipfile.ZipFile(path) as archive:
                    rels=ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
                    targets={r.get('Id'):r.get('Target') for r in rels if r.get('TargetMode')!='External'}
                    document=ET.fromstring(archive.read('xl/workbook.xml'))
                    for node in document.findall('m:sheets/m:sheet',ns):
                        target=targets.get(node.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'),'')
                        member=target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join('xl',target))
                        if not member.startswith('xl/worksheets/'):continue
                        with archive.open(member) as stream:
                            ranges=[]
                            for _,element in ET.iterparse(stream,events=('end',)):
                                if element.tag=='{'+ns['m']+'}mergeCell':ranges.append(CellRange(element.attrib['ref']))
                                element.clear()
                            merges[node.get('name')]=ranges
                book=load_workbook(path,read_only=True,data_only=True)
                tables=[]
                try:
                    for sheet in book:
                        if (sheet.max_row or 0)*(sheet.max_column or 0)>self.settings.max_table_cells:
                            raise IntegrationError("PARSER_LIMIT_EXCEEDED","Workbook dimension limit exceeded")
                        rows=[];sources=[]
                        for ri,row in enumerate(sheet,1):
                            values=[];refs=[]
                            for ci,cell in enumerate(row,1):
                                v=cell.value
                                # A simple display precision is a source format,
                                # not rounding chosen by the analysis engine.
                                fmt=getattr(cell,'number_format','General')
                                if isinstance(v,(int,float)) and not isinstance(v,bool) and re.fullmatch(r'0\.0+',fmt):
                                    value=format(v,'.'+str(len(fmt)-2)+'f')
                                else:value=v.isoformat() if isinstance(v,datetime) else str(v) if v is not None else ''
                                values.append(value);refs.append({'sheet':sheet.title,'cell':get_column_letter(ci)+str(ri),'number_format':fmt,
                                                                 'stored_value':v.isoformat() if isinstance(v,datetime) else str(v) if v is not None else ''})
                            rows.append(values);sources.append(refs)
                        for merged in merges.get(sheet.title,[]):
                            if merged.max_row>len(rows) or merged.max_col>len(rows[0]):raise IntegrationError('PARSER_REJECTION','Merge outside worksheet dimensions')
                            anchor=get_column_letter(merged.min_col)+str(merged.min_row)
                            for ri in range(merged.min_row-1,merged.max_row):
                                for ci in range(merged.min_col-1,merged.max_col):
                                    rows[ri][ci]=rows[merged.min_row-1][merged.min_col-1]
                                    sources[ri][ci].update(merge=str(merged),anchor=anchor)
                        if rows:
                            sheet_table={"name":sheet.title,"headers":rows[0],"rows":rows[1:],
                                         'cell_sources':sources,'location':{'sheet':sheet.title}}
                            from src.document_tables import stage3b_structured_rag_enabled, split_horizontal_subtables
                            if stage3b_structured_rag_enabled():
                                tables.extend(split_horizontal_subtables(sheet_table))
                            else:
                                tables.append(sheet_table)
                finally:book.close()
                from src.document_tables import render_tables
                text,locations=render_tables(tables)
                if len(text)>self.settings.max_text_chars:raise IntegrationError('PARSER_LIMIT_EXCEEDED','Text parser size limit exceeded')
                return Extraction(text=text,tables=tables,locations=locations)
            # Reuse existing PDF/DOCX MarkItDown/cleaning code; disable implicit LLM/OCR defaults.
            from src.converter import FileConverter
            class DeterministicConverter(FileConverter):
                def _build_default_llm_client(self,llm_model=None):return None
                def _extract_pdf_page_text(self,input_file,page_num):
                    raw=super()._extract_pdf_page_text(input_file,page_num)
                    self.page_texts=getattr(self,'page_texts',[])+[(page_num,self._normalize_pdf_text(raw))]
                    return raw
            converter=DeterministicConverter()
            result=converter.convert_file(str(path),str(path.with_suffix(".parsed.md")))
            if result.get("status")!="success":raise IntegrationError("PARSER_REJECTION","Existing document parser rejected source")
            text=result.get("content","");locations=[]
            for page,quote in getattr(converter,'page_texts',[]):
                if quote and text.count(quote)==1:
                    start=text.index(quote);locations.append({'start':start,'end':start+len(quote),'kind':'pdf_page','page':page})
            tables=[]
            if suffix=='.docx':
                from xml.etree import ElementTree as ET
                ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
                with zipfile.ZipFile(path) as archive:document=ET.fromstring(archive.read('word/document.xml'))
                count=0
                for ti,table in enumerate(document.findall('.//w:tbl',ns)):
                    rows=[];sources=[]
                    for ri,row in enumerate(table.findall('w:tr',ns)):
                        values=[];refs=[]
                        for ci,cell in enumerate(row.findall('w:tc',ns)):
                            value='\n'.join(''.join(n.text or '' for n in paragraph.findall('.//w:t',ns)) for paragraph in cell.findall('w:p',ns))
                            span=cell.find('w:tcPr/w:gridSpan',ns);span=int(span.get('{'+ns['w']+'}val','1')) if span is not None else 1
                            if not 1<=span<=self.settings.max_table_cells:raise IntegrationError('PARSER_LIMIT_EXCEEDED','Table span limit exceeded')
                            vertical=cell.find('w:tcPr/w:vMerge',ns)
                            ref={'part':'word/document.xml','table':ti+1,'row':ri+1,'cell':ci+1,'grid_span':span}
                            if vertical is not None:ref['vertical_merge']=vertical.get('{'+ns['w']+'}val','continue')
                            # A continuation with no source text stays unknown.
                            values.extend([value]*span);refs.extend([ref]*span);count+=span
                            if count>self.settings.max_table_cells:raise IntegrationError('PARSER_LIMIT_EXCEEDED','Table cell limit exceeded')
                        rows.append(values);sources.append(refs)
                    if len(rows)>=2:tables.append({'name':'word-table-'+str(ti+1),'headers':rows[0],'rows':rows[1:],
                                                   'cell_sources':sources,'location':{'part':'word/document.xml'}})
            if suffix=='.pdf':
                # Ruled tables and explicitly structured aligned text grids.
                import pdfplumber
                from src.document_tables import pdf_tables,continue_header
                cells=0;previous=None
                with pdfplumber.open(path) as pdf:
                    for page_no,page in enumerate(pdf.pages,1):
                        page_tables=[]
                        for ti,(table,strategy) in enumerate(pdf_tables(page,previous)):
                            rows=table.extract();cells+=sum(len(r) for r in rows)
                            if cells>self.settings.max_table_cells:raise IntegrationError('PARSER_LIMIT_EXCEEDED','Table cell limit exceeded')
                            if len(rows)<2 or max((len(r) for r in rows),default=0)<2 or sum(any(v and str(v).strip() for v in r) for r in rows)<2:continue
                            rows=[[str(v or '') for v in r] for r in rows]
                            anchors={tuple(cell):(ri,ci,rows[ri][ci]) for ri,row in enumerate(table.rows) for ci,cell in enumerate(row.cells) if cell}
                            xs=sorted({v for box in anchors for v in (box[0],box[2])});ys=sorted({v for box in anchors for v in (box[1],box[3])})
                            sources=[]
                            for ri,row in enumerate(table.rows):
                                refs=[]
                                for ci,cell in enumerate(row.cells):
                                    ref={'page':page_no,'bbox':[round(float(v),2) for v in cell] if cell else None}
                                    # Fill only a single geometrically declared
                                    # spanning cell, never a blank numeric result.
                                    if cell is None and len(xs)==len(row.cells)+1 and len(ys)==len(rows)+1:
                                        owners=[(box,owner) for box,owner in anchors.items() if box[0]<=xs[ci] and box[2]>=xs[ci+1] and box[1]<=ys[ri] and box[3]>=ys[ri+1]]
                                        if len(owners)==1:
                                            box,(ar,ac,value)=owners[0];rows[ri][ci]=value
                                            ref.update(bbox=[round(float(v),2) for v in box],anchor={'row':ar+1,'column':ac+1})
                                    refs.append(ref)
                                sources.append(refs)
                            found={'name':'page-'+str(page_no)+'-table-'+str(ti+1),'headers':rows[0],'rows':rows[1:],
                                   'location':{'page':page_no,'bbox':[round(float(v),2) for v in table.bbox],'page_height':round(float(page.height),2),'strategy':strategy},'cell_sources':sources}
                            top=max(0,table.bbox[1])
                            if top>0:
                                caption=page.crop((0,max(0,top-65),page.width,min(top,page.height))).extract_text() or ''
                                identifiers=re.findall(r'(?:\bTable\b|表)\s*(\d+(?:[.-]\d+)*)',caption,re.I)
                                if len(set(identifiers))==1:found['location']['caption_key']=identifiers[0]
                            continue_header(found,previous,page.extract_text() or '',page.height)
                            if strategy=='aligned_text' and not found.get('header_origin'):
                                from src.document_tables import header_index
                                if header_index([found['headers'],*found['rows']]) is None:continue
                            page_tables.append(found)
                        tables+=page_tables
                        previous=max(page_tables,key=lambda t:t['location']['bbox'][3]) if page_tables else None
            if tables:
                from src.document_tables import render_tables
                text,table_locations=render_tables(tables,text);locations+=table_locations
                if len(text)>self.settings.max_text_chars:raise IntegrationError('PARSER_LIMIT_EXCEEDED','Text parser size limit exceeded')
            return Extraction(text=text,locations=locations,tables=tables)
        except IntegrationError:raise
        except (ImportError,ModuleNotFoundError):
            raise IntegrationError("UNSUPPORTED_DOCUMENT_FORMAT","Parser dependency unavailable") from None
        except Exception:raise IntegrationError("PARSER_REJECTION","Document parser rejected source") from None

def normalize(extraction,job,rules):
    data=extraction.model_dump()
    data["text"]="\n".join(line.rstrip() for line in extraction.text.replace("\r\n","\n").split("\n")).strip()
    metrics=list(data["metrics"])
    recognized_tables=set()
    for table in extraction.tables:
        headers=[str(x).strip().lower() for x in table["headers"]]
        for rule in rules:
            # Rules are configuration, not LLM decisions. Require exact schema and explicit unit.
            if rule["timestamp"].lower() not in headers or rule["value"].lower() not in headers:continue
            recognized_tables.add(table["name"])
            for i,row in enumerate(table["rows"]):
                if len(row)!=len(headers):raise IntegrationError("SCHEMA_VALIDATION_FAILED","Recognized metric row shape invalid")
                try:
                    metrics.append(Metric(key=stable_id(table["name"],rule["metric"],i),
                        timestamp=datetime.fromisoformat(str(row[headers.index(rule["timestamp"].lower())]).replace("Z","+00:00")),
                        metric=rule["metric"],value=float(row[headers.index(rule["value"].lower())]),unit=rule["unit"]).model_dump())
                except Exception:raise IntegrationError("SCHEMA_VALIDATION_FAILED","Recognized numeric row invalid") from None
    data["metrics"]=metrics
    if recognized_tables:
        # Raw recognized numeric series stay in typed artifacts/Timescale, never Qdrant.
        data["text"]="\n\n".join(t["name"]+"\n"+" | ".join(str(x) for x in t["headers"])+"\n"+"\n".join(" | ".join(str(x) for x in r) for r in t["rows"]) for t in extraction.tables if t["name"] not in recognized_tables)
    from src.document_intelligence import remap_locations
    data['locations']=remap_locations(extraction.text,data['text'],extraction.locations)
    # Table rows may repeat; remap by the normalization transform itself rather
    # than searching for an allegedly unique cell quotation.
    leading=len('\n'.join(x.rstrip() for x in extraction.text.replace('\r\n','\n').split('\n')))-len('\n'.join(x.rstrip() for x in extraction.text.replace('\r\n','\n').split('\n')).lstrip())
    if not recognized_tables:
        for table in data['tables']:
            for span in table.get('row_spans',[]):
                a,b=span['start'],span['end']
                prefix='\n'.join(x.rstrip() for x in extraction.text[:a].replace('\r\n','\n').split('\n'))
                quote='\n'.join(x.rstrip() for x in extraction.text[a:b].replace('\r\n','\n').split('\n'))
                span['start']=max(0,len(prefix)-leading);span['end']=span['start']+len(quote)
    else:
        # Recognized timestamped numeric tables were removed from readable text.
        data['tables']=[{k:v for k,v in t.items() if k!='row_spans'} for t in data['tables']]
    try:
        result=Extraction.model_validate(data)
        keys={x.key for x in result.entities}
        if len(keys)!=len(result.entities) or any(r.source not in keys or r.target not in keys for r in result.relations):
            raise ValueError("invalid entity references")
        return result
    except Exception:raise IntegrationError("SCHEMA_VALIDATION_FAILED","Typed extraction schema invalid") from None

class Pipeline:
    def run_report(self,job,path):
        from .report_adapter import REPORT_PARSER_VERSION,REPORT_EXTRACTION_VERSION
        self.repo.phase(job,"Parsing")
        from .access_policy import require_processing_policy
        require_processing_policy(job,"TestReport",enforce=True)
        pkg=self.reports.parse(path,job)
        checkpoint=self.repo.checkpoints(job);references={}
        for phase,write in (("TimescaleDB",self.reports.write_numeric),("Neo4j",self.reports.write_graph),("Qdrant",self.reports.write_vectors)):
            self.repo.phase(job,phase)
            if phase in checkpoint:references[phase]=checkpoint[phase];continue
            require_processing_policy(job,"TestReport",enforce=True)
            try:result=write(pkg)
            except IntegrationError:raise
            except Exception:raise IntegrationError("STORAGE_UNAVAILABLE",phase+" writer unavailable",True) from None
            self.repo.checkpoint(job,phase,result)
            references[phase]=result
        require_processing_policy(job,"TestReport",enforce=True)
        self.repo.finish(job,references,REPORT_PARSER_VERSION,REPORT_EXTRACTION_VERSION)

    def __init__(self,settings,repository,client,writers,parser=None,extractor=None,numeric_rules=(),reports=None):
        self.settings,self.repo,self.client,self.writers=settings,repository,client,writers
        self.reports=reports # ReportAdapter: workbooks with a registered report template skip the generic extraction
        self.parser=parser or Parser(settings)
        self.extractor=extractor # controlled service returns typed content; never receives writer tools
        self.numeric_rules=numeric_rules
    def run(self,job):
        import os
        if os.getenv('KM_ENV')=='dev_isolated' and self.settings.testreport_ingestion_enabled and str(job['document_id']) not in self.settings.testreport_document_ids:
            raise IntegrationError('TESTREPORT_OUTSIDE_PILOT','TestReport document outside approved pilot')
        from .access_policy import require_processing_policy
        from src.egress_governance import classify_source_egress, egress_metadata_fields, local_only_egress_scope
        from contextlib import nullcontext
        initial_policy=require_processing_policy(job,"TestReport",enforce=True)
        egress=classify_source_egress(
            source_type="TestReport",
            document_id=str(job.get("document_id") or ""),
            access_scope=(initial_policy.get("accessScope") if isinstance(initial_policy,dict) else None),
            owning_department=(initial_policy.get("owningDepartment") if isinstance(initial_policy,dict) else None),
            filename=job.get("file_name"),
        )
        job["_egress_metadata"]=egress_metadata_fields(egress)
        s=self.settings
        root=Path(s.storage_root)/str(job["job_id"])
        # Original filename is never a directory or storage identity.
        path=root/("source-"+str(job["lease_token"])+Path(job["file_name"]).suffix.lower())
        self.repo.phase(job,"Downloading")
        digest=self.client.download(job,path)
        self.repo.set_hash(job,digest)
        job['content_sha256']=digest
        self.repo.phase(job,"Validating")
        suffix=validate_file(path,job,s)
        if suffix=='.pdf' and s.testreport_ingestion_enabled:
            from .v2_pipeline import validate_v2_file
            validate_v2_file(path,suffix,job['file_name'],s)
        if self.reports is not None and self.reports.matches(job,path):return self.run_report(job,path)
        checkpoint=self.repo.checkpoints(job)
        canonical=root/("extracted-"+str(job["lease_token"])+".json")
        if "Extraction" in checkpoint:
            try:
                canonical=Path(checkpoint["Extraction"]["artifact"])
                if canonical.resolve().parent!=root.resolve():raise ValueError()
                raw=canonical.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=checkpoint["Extraction"]["sha256"]:raise ValueError()
                extraction=Extraction.model_validate_json(raw)
            except Exception:raise IntegrationError("CHECKPOINT_ARTIFACT_INVALID","Canonical extraction artifact unavailable") from None
        else:
            self.repo.phase(job,"Parsing")
            extraction=self.parser.parse(path,suffix)
            if suffix=='.pdf' and s.testreport_ingestion_enabled:
                from .pdf_report import labeled_pdf_report
                extraction=labeled_pdf_report(extraction,job)
            if self.extractor:
                self.repo.phase(job,"Extracting")
                require_processing_policy(job,"TestReport",enforce=True)
                ext_scope=(lambda: local_only_egress_scope("v1_extract",sources=[str(job.get("document_id") or "")])) if egress["local_only"] else nullcontext
                with ext_scope():
                    try:extraction=Extraction.model_validate(self.extractor(extraction.model_dump()))
                    except Exception:raise IntegrationError("SCHEMA_VALIDATION_FAILED","Semantic extraction schema invalid") from None
            self.repo.phase(job,"Normalizing")
            extraction=normalize(extraction,job,self.numeric_rules)
            # Sticky re-classification after text extraction (e.g. explicit CONFIDENTIAL marker)
            egress=classify_source_egress(
                source_type="TestReport",
                document_id=str(job.get("document_id") or ""),
                access_scope=(initial_policy.get("accessScope") if isinstance(initial_policy,dict) else None),
                owning_department=(initial_policy.get("owningDepartment") if isinstance(initial_policy,dict) else None),
                filename=job.get("file_name"),
                content_sample=extraction.text[:4000],
                existing_local_only=egress["local_only"],
                existing_egress_policy=egress["egress_policy"],
            )
            job["_egress_metadata"]=egress_metadata_fields(egress)
            extraction=enrich_extraction(extraction,job=job)
            raw=extraction.model_dump_json().encode()
            temp=root/("extracted-"+str(job["lease_token"])+".tmp")
            temp.write_bytes(raw)
            temp.replace(canonical)
            self.repo.checkpoint(job,"Extraction",{"sha256":hashlib.sha256(raw).hexdigest(),"artifact":str(canonical)})
        if not extraction.text and not extraction.metrics and not extraction.entities:
            raise IntegrationError("EMPTY_EXTRACTION","No validated knowledge extracted")
        job['_document_intelligence']=extraction.intelligence
        meta=lineage(job)
        checkpoint=self.repo.checkpoints(job)
        references={}
        for phase,writer,items in (
            ("Storage",self.writers["storage"],extraction),
            ("Qdrant",self.writers.get("qdrant"),extraction.text),
            ("Neo4j",self.writers.get("neo4j"),(extraction.entities,extraction.relations)),
            ("TimescaleDB",self.writers.get("timescale"),extraction.metrics),
            ("ReportPackage",self.writers.get("report_package"),extraction if suffix=='.pdf' and s.testreport_ingestion_enabled else None)):
            applicable=bool(items) if phase not in ("Storage","Neo4j") else phase=="Storage" or bool(items[0] or items[1])
            if not applicable:continue
            if writer is None:raise IntegrationError("STORAGE_UNAVAILABLE","Required "+phase+" writer unavailable",True)
            self.repo.phase(job,phase)
            if phase in checkpoint:references[phase]=checkpoint[phase];continue
            require_processing_policy(job,"TestReport",enforce=True)
            try:result=writer.write(items,meta,job)
            except IntegrationError:raise
            except Exception:raise IntegrationError("STORAGE_UNAVAILABLE",phase+" writer unavailable",True) from None
            self.repo.checkpoint(job,phase,result)
            references[phase]=result
        self.repo.finish(job,references,PARSER_VERSION,EXTRACTION_VERSION)


def enrich_extraction(extraction, semantic=None, job=None, multimodal_evidence=None):
    """Project quoted observations into the existing source-version graph model."""
    from src.document_intelligence import understand
    structured=[t for t in extraction.tables if t.get('row_spans')]
    analysis=understand(extraction.text,semantic,extraction.locations,tables=structured or None,multimodal_evidence=multimodal_evidence)
    if job is not None:
        from src.document_intelligence import compile_document
        ref={'document_id':str(job.get('document_id') or job.get('document_file_id')),'version':int(job.get('version') or 1),'source_type':job.get('source_type') or ('DocumentLibraryFile' if job.get('document_file_id') else 'TestReport'),'source_entity_id':str(job['source_entity_id']) if job.get('source_entity_id') else None}
        analysis['compiled']=compile_document(analysis,ref,job.get('expected_sha256') or job.get('content_sha256'))
    entities=list(extraction.entities);relations=list(extraction.relations);keys={e.key for e in entities}
    if not analysis['observations'] and not analysis['sections'] and not analysis.get('engineering_tables',{}).get('records'):
        return extraction.model_copy(update={'intelligence':analysis})
    prefix='understanding:'
    while any(k.startswith(prefix) for k in keys):prefix='_'+prefix
    root=prefix+'document'
    if root not in keys:entities.append(Entity(key=root,kind='Document',name='來源文件'))
    for section in analysis['sections']:
        key=prefix+'section:'+section['id'];entities.append(Entity(key=key,kind='Section',name=section['title'][:1024],evidence=section['evidence']))
        relations.append(Relation(source=root,target=key,kind='HAS_SECTION',evidence=section['evidence']))
    for fact in analysis['observations']:
        key=prefix+'fact:'+fact['id'];entities.append(Entity(key=key,kind=fact['kind'],name=(fact['label']+': '+fact['value'])[:1024],evidence=fact['evidence']))
        section=next((x for x in analysis['sections'] if x['id']==fact['evidence'].get('section_id')),None)
        relations.append(Relation(source=prefix+'section:'+section['id'] if section else root,target=key,kind='MENTIONS',evidence=fact['evidence']))
    for index,rel in enumerate(analysis['relations']):
        a=prefix+'quoted:'+str(index)+':source';b=prefix+'quoted:'+str(index)+':target'
        entities.extend([Entity(key=a,kind='TechnicalEntity',name=rel['source'][:1024],evidence=rel['evidence']),Entity(key=b,kind='TechnicalEntity',name=rel['target'][:1024],evidence=rel['evidence'])])
        relations.append(Relation(source=a,target=b,kind=rel['predicate'][:64],evidence=rel['evidence']))
    for index,prop in enumerate(analysis.get('engineering_tables',{}).get('records',[])):
        key=prefix+'property:'+str(index)
        proof={**prop['evidence'],'property':{k:v for k,v in prop.items() if k!='evidence'}}
        entities.append(Entity(key=key,kind='EngineeringProperty',name=(prop['attribute']+': '+prop['raw_value'])[:1024],evidence=proof))
        relations.append(Relation(source=root,target=key,kind='HAS_PROPERTY',evidence=proof))
    return extraction.model_copy(update={'intelligence':analysis,'entities':entities,'relations':relations})
