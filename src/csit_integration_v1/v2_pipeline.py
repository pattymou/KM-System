"""Spec v1.4 ingestion: every formally archived file is a job. Download + SHA256 -> parse -> index -> Completed.result (v2).

A file KM cannot read is not skipped: the job ends Failed with a specific code (spec 0, 4.1, 5.3).
"""
import json,re,shutil,zipfile,os
from datetime import datetime,timezone
from html import unescape
from pathlib import Path
from .embedding_text import embedding_text
from . import pdf_ocr
from .errors import IntegrationError,LeaseLost
from .pipeline import FORMAT_MIME,Parser,Extraction,validate_file,check_ooxml,normalize,stable_id
from .doclib_metadata import detect_language,clean_semantic,semantic_warning,_page_count
from .v2_models import SOURCE_SPECIFIC_DEFAULTS,validate_result_v2
from .doclib_metadata import zone_fields
from .zones import ZONE_BY_ID,zone_by_classification

PARSER_VERSION="km-csit-v2-parser-v1"
PATCH_SUFFIXES=(".patch",".diff")
PARSEABLE=tuple(FORMAT_MIME)+(".md",".pptx")+PATCH_SUFFIXES
IMAGE_SUFFIXES=(".png",".jpg",".jpeg",".gif",".bmp",".tif",".tiff",".webp")
OLE_MAGIC=b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" # password-protected Office files are OLE containers, not zip packages
# Codes of spec 5.3. Anything the v1 validators raise is renamed here so CSIT sees one vocabulary.
CODE_MAP={"UNSUPPORTED_DOCUMENT_FORMAT":"UNSUPPORTED_FORMAT","CORRUPT_DOCUMENT":"CORRUPT_FILE","INVALID_FILE_SIGNATURE":"MALWARE_DETECTED",
          "PARSER_REJECTION":"PARSER_ERROR","SCHEMA_VALIDATION_FAILED":"PARSER_ERROR"}

def v2_dir(root,event_id):
    return Path(root)/"v2"/str(event_id)

def identity_payload(job):
    value={"source_type":job["source_type"],"source_entity_id":str(job["source_entity_id"]),
           "document_id":str(job["document_id"]),"document_version":job["version"]}
    if job.get('_compile_revision') and job['source_entity_id'] is None:
        value.pop('source_entity_id')
        if job['source_type']=='DocumentLibraryFile':value['document_file_id']=str(job['document_id'])
    return value

def renamed(error):
    code=CODE_MAP.get(error.code,error.code)
    return error if code==error.code else IntegrationError(code,error.message,error.retryable)

class V2Parser(Parser):
    """The v1 parser plus Markdown and PowerPoint (text of the slides, no macros or embedded objects executed)."""
    def parse(self,path,suffix):
        if suffix==".md":
            text=path.read_text(encoding="utf-8-sig",errors="strict")
            if len(text)>self.settings.max_text_chars:raise IntegrationError("PARSER_LIMIT_EXCEEDED","Text parser size limit exceeded")
            return Extraction(text=text)
        if suffix==".pptx":
            try:
                with zipfile.ZipFile(path) as z:
                    slides=sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml",n)),key=lambda n:int(re.findall(r"\d+",n)[0]))
                    parts=[];locations=[];offset=0
                    for n in slides:
                        runs=[unescape(x) for x in re.findall(r"<a:t>([^<]*)</a:t>",z.read(n).decode("utf-8","replace"))]
                        part="\n".join(r for r in runs if r.strip())
                        if part:
                            locations.append({'start':offset,'end':offset+len(part),'kind':'office_part','part':n})
                            parts.append(part);offset+=len(part)+2
                text="\n\n".join(p for p in parts if p)
            except zipfile.BadZipFile:raise IntegrationError("CORRUPT_DOCUMENT","Office archive invalid") from None
            if len(text)>self.settings.max_text_chars:raise IntegrationError("PARSER_LIMIT_EXCEEDED","Text parser size limit exceeded")
            return Extraction(text=text,locations=locations)
        if suffix in PATCH_SUFFIXES:return parse_patch(path,self.settings)
        return super().parse(path,suffix)

def parse_patch(path,settings):
    """A patch is read as plain text and never applied or executed: the diff stays as written, and each hunk is preceded by the file it changes
    so a chunk taken from the middle of a long diff still names its file. The per-file counts go to a table."""
    raw=path.read_bytes()
    if len(raw)>settings.max_text_chars*4:raise IntegrationError("PARSER_LIMIT_EXCEEDED","Text parser size limit exceeded")
    try:text=raw.decode("utf-8-sig")
    except UnicodeDecodeError:raise IntegrationError("CORRUPT_FILE","Patch is not valid UTF-8 text") from None
    if len(text)>settings.max_text_chars:raise IntegrationError("PARSER_LIMIT_EXCEEDED","Text parser size limit exceeded")
    files,order,out,current=({}),[],[],None
    def entry(name):
        if name not in files:files[name]={"additions":0,"deletions":0,"hunks":0};order.append(name)
        return files[name]
    lines=text.replace("\r\n","\n").split("\n")
    in_hunk=False
    for i,line in enumerate(lines):
        m=re.match(r"diff --git a/(.+?) b/(.+)$",line)
        if m:current=m.group(2);entry(current);in_hunk=False
        elif line.startswith("+++ ") and not in_hunk:
            name=re.sub(r"\t.*$","",line[4:]).strip()
            name=name[2:] if name.startswith("b/") else name
            if name and name!="/dev/null":current=name;entry(current)
            elif i>0 and lines[i-1].startswith("--- "):
                old=re.sub(r"\t.*$","",lines[i-1][4:]).strip();current=old[2:] if old.startswith("a/") else old;entry(current)
        elif line.startswith("@@") and current is not None:
            entry(current)["hunks"]+=1;in_hunk=True
            out.append("[file: "+current+"]")
        elif in_hunk and line.startswith("+"):entry(current)["additions"]+=1
        elif in_hunk and line.startswith("-"):entry(current)["deletions"]+=1
        out.append(line)
    tables=[]
    if order:tables=[{"name":"PatchFiles","headers":["path","additions","deletions","hunks"],
        "rows":[[n,files[n]["additions"],files[n]["deletions"],files[n]["hunks"]] for n in order[:2000]]}]
    return Extraction(text="\n".join(out),tables=tables)

def validate_v2_file(path,suffix,name,settings):
    """Format gate. Executable content, broken containers and password-protected documents get their own codes."""
    if path.stat().st_size==0:raise IntegrationError("CORRUPT_FILE","Empty source document")
    with path.open("rb") as f:head=f.read(16)
    if head.startswith((b"MZ",b"\x7fELF")):raise IntegrationError("MALWARE_DETECTED","Executable content rejected")
    if suffix in (".docx",".xlsx",".pptx") and head.startswith(OLE_MAGIC):
        raise IntegrationError("ENCRYPTED_DOCUMENT","The document is password protected")
    if suffix==".pdf":
        if not head.startswith(b"%PDF-"):raise IntegrationError("CORRUPT_FILE","PDF signature invalid")
        try:from pypdf import PdfReader
        except ImportError:PdfReader=None
        if PdfReader is not None:
            try:
                if PdfReader(str(path)).is_encrypted:raise IntegrationError("ENCRYPTED_DOCUMENT","The document is password protected")
            except IntegrationError:raise
            except Exception:raise IntegrationError("CORRUPT_FILE","PDF cannot be read") from None
        else:
            # Runtime images may provide pdfplumber instead of pypdf. Never
            # silently skip structural/encryption validation in that runtime.
            try:
                import pdfplumber
                from pdfminer.pdfdocument import PDFPasswordIncorrect
            except ImportError:
                raise IntegrationError('PDF_VALIDATOR_UNAVAILABLE','PDF structural validator unavailable') from None
            try:
                with pdfplumber.open(path) as pdf:
                    if not pdf.pages:raise ValueError()
            except PDFPasswordIncorrect:
                raise IntegrationError('ENCRYPTED_DOCUMENT','The document is password protected') from None
            except Exception:raise IntegrationError('CORRUPT_FILE','PDF cannot be read') from None
    if suffix==".pptx":check_ooxml(path,"ppt/presentation.xml",settings)
    elif suffix in FORMAT_MIME:
        validate_file(path,{"file_name":name,"content_type":FORMAT_MIME[suffix]},settings) # MIME is advisory; extension and signature decide
    elif suffix==".md":
        try:path.read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError:raise IntegrationError("CORRUPT_FILE","Markdown is not valid UTF-8") from None
    elif suffix in PATCH_SUFFIXES:
        data=path.read_bytes()
        if b"\x00" in data:raise IntegrationError("CORRUPT_FILE","Patch contains binary data")
        if head.startswith((b"#!",b"PK\x03\x04")):raise IntegrationError("MALWARE_DETECTED","Script or archive content rejected")
        try:data.decode("utf-8-sig")
        except UnicodeDecodeError:raise IntegrationError("CORRUPT_FILE","Patch is not valid UTF-8 text") from None
    elif suffix in IMAGE_SUFFIXES:
        from .image_reader import inspect
        inspect(path,suffix)

def source_specific(job,extraction,suffix,sem):
    out=dict(SOURCE_SPECIFIC_DEFAULTS.get(job["source_type"],{}))
    sheets=[t["name"] for t in extraction.tables] if suffix==".xlsx" else []
    if "sheetNames" in out:out["sheetNames"]=sheets
    # EquipmentAttachment is the source type the CSIT device cross-document synthesis reads (spec part 3): these three fields carry the
    # real, document-grounded specs/capability/limitations a single attachment contributes, instead of staying permanently empty.
    if job["source_type"]=="EquipmentAttachment":
        if "specifications" in out:out["specifications"]=sem["specifications"]
        if "capabilitySummary" in out:out["capabilitySummary"]=sem["capabilitySummary"]
        if "limitations" in out:out["limitations"]=sem["limitations"]
    return out

def build_result_v2(job,extraction,suffix,source_path,semantic,index_id,chunk_count,indexed_at,warnings=(),method="Text",ocr_used=False):
    text=extraction.text
    sem=clean_semantic(semantic,text)
    warnings=list(warnings)
    warning=semantic_warning(semantic)
    if warning:warnings.append(warning)
    result={
      "metadataSchemaVersion":"2.0",
      "document":{"title":sem["title"],"documentType":sem["documentType"],"summary":sem["summary"],"language":detect_language(text),
        "documentDate":None,"authors":[],"department":None,"documentVersionLabel":None,"keywords":sem["keywords"],"tags":[]},
      "technical":{"productNames":sem["productNames"],"modelNumbers":sem["modelNumbers"],"vendorNames":sem["vendorNames"],
        "technologies":sem["technologies"],"standards":sem["standards"],"softwareVersions":sem["softwareVersions"],
        "hardwareVersions":sem["hardwareVersions"],"projectNames":sem["projectNames"],"testItems":sem["testItems"],
        "measurements":sem["measurements"],"issueKeys":sem["issueKeys"],"errorCodes":sem["errorCodes"]},
      "extraction":{"sourceFormat":suffix.lstrip("."),"method":method,"pageCount":_page_count(source_path,suffix),
        "sheetNames":[t["name"] for t in extraction.tables] if suffix==".xlsx" else [],
        "extractedCharacterCount":len(text),"ocrUsed":ocr_used},
      "indexing":{"status":"Completed","indexId":index_id,"chunkCount":chunk_count,
        "indexedAt":indexed_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
      "warnings":warnings,
      "sourceSpecific":source_specific(job,extraction,suffix,sem)}
    validate_result_v2(result)
    return result

def metadata_payload(change_payload):
    """The index payload a metadata change produces. Complete new values: an empty list clears the old one."""
    policy=change_payload.get("accessPolicy")
    acl = {"access_policy":policy,"permission_version":policy["permissionVersion"],"policy_hash":policy["policyHash"]} if policy else {}
    changed=set(change_payload.get("changedFields") or [])
    if changed and changed <= {"accessPolicy","accessPolicy.revoked"}:return acl
    cls=change_payload["classification"]
    a=change_payload["attributes"]
    names={k:(cls.get(k) or {}).get("name") for k in ("l1","l2","l3")}
    out={"classification":names,"classification_ids":{k:(cls.get(k) or {}).get("id") for k in ("l1","l2","l3")},
         "tags":a["tags"],"keywords":a["keywords"],"display_name":a["displayName"],
         "model_numbers":a["modelNumbers"],"vendor_reference":a["vendorReference"]}
    # A document moved to another CSIT classification moves to the zone that classification maps to; when the table does not decide, the zone KM chose from the content stays.
    zone_id=zone_by_classification(names["l1"],names["l2"],names["l3"]) if change_payload.get("sourceType")!="TestReport" else None
    if zone_id:out.update({"zone_id":zone_id,"topic_zone":ZONE_BY_ID[zone_id],"zone_basis":"classification_table"})
    return {**out,**acl}

class V2QdrantWriter:
    """Chunks go to the document-library collection stamped with the exact source identity (source, entity, document, version)."""
    FIELDS=("source_entity_id","document_id","document_version","source_type","csit_job_id","document_file_id")
    def __init__(self,client,collection,embedder,chunk_size,extra_collections=()):
        self.client,self.collection,self.embedder,self.chunk_size=client,collection,embedder,chunk_size
        self.extra_collections=tuple(extra_collections) # Test Report v1 vectors live in the report collections
    def ensure_index(self):
        from qdrant_client.models import PayloadSchemaType
        for field in self.FIELDS+("zone_id","topic_zone"):
            try:self.client.create_payload_index(self.collection,field,field_schema=PayloadSchemaType.INTEGER if field=="document_version" else PayloadSchemaType.KEYWORD)
            except Exception:pass
    @staticmethod
    def flt(source_entity_id,document_id,version):
        from qdrant_client.models import FieldCondition,Filter,MatchValue
        return Filter(must=[FieldCondition(key="source_entity_id",match=MatchValue(value=str(source_entity_id))),
                            FieldCondition(key="document_id",match=MatchValue(value=str(document_id))),
                            FieldCondition(key="document_version",match=MatchValue(value=int(version)))])
    def write(self,text,job,overrides=None,semantic=None):
        from qdrant_client.models import PointStruct
        ident=identity_payload(job)
        spans=[(i,text[i:i+self.chunk_size]) for i in range(0,len(text),self.chunk_size) if text[i:i+self.chunk_size].strip()]
        chunks=[value for _,value in spans]
        compilation=job.get('_compile_revision')
        if compilation and not re.fullmatch('[0-9a-f]{64}',compilation):raise IntegrationError('COMPILE_REVISION_INVALID','Invalid compile revision')
        reuse=job.get('_reuse_vectors',{}) if compilation else {}
        missing=list(dict.fromkeys(c for c in chunks if c not in reuse)) if compilation else chunks
        generated=self.embedder([embedding_text(c) for c in missing]) if missing else []
        if len(generated)!=len(missing):raise IntegrationError('EMBEDDING_INVALID','Embedding result shape invalid')
        vectors_by_text={**reuse,**dict(zip(missing,generated))}
        vectors=[vectors_by_text[c] for c in chunks] if compilation else generated
        if len(vectors)!=len(chunks):raise IntegrationError("EMBEDDING_INVALID","Embedding result shape invalid")
        req=job["request_payload"]
        cls={k:(v or {}).get("name") for k,v in (req.get("classification") or {}).items() if isinstance(v,dict) or v is None}
        ids={k:(v or {}).get("id") for k,v in (req.get("classification") or {}).items() if isinstance(v,dict) or v is None}
        src=req.get("source") or {}
        from .doclib_metadata import classification_payload
        extra={**classification_payload(semantic,text),"classification":cls,"classification_ids":ids,**zone_fields(job["source_type"],cls,semantic,text),**(overrides or {})}
        # A re-ingest of the same version replaces its points instead of accumulating stale ones.
        if not compilation:self.client.delete(self.collection,points_selector=self.flt(job["source_entity_id"],job["document_id"],job["version"]),wait=True)
        from src.document_intelligence import chunk_understanding
        analysis=job.get('_document_intelligence')
        def source_location(start,end):
            if not analysis:return {}
            positions=[r for r in analysis.get('source_locations',[]) if r['start']<end and r['end']>start]
            pages=sorted({r['page'] for r in positions if type(r.get('page')) is int}|
                         {r['header_origin']['page'] for r in positions if isinstance(r.get('header_origin'),dict) and type(r['header_origin'].get('page')) is int})
            return {'location':{'kind':'pdf_page','pages':pages}} if pages else {}
        points=[PointStruct(id=stable_id("CSIT",job["source_type"],str(job["source_entity_id"]),str(job["document_id"]),job["version"],job["expected_sha256"],"chunk",i,*((compilation,) if compilation else ())),
            vector=v,payload={"content":t,"source_system":"CSIT",**ident,"csit_job_id":str(job["csit_job_id"]),"event_id":str(job["event_id"]),
                "doc_name":job["original_file_name"],"source_name":job["original_file_name"],"source_ext":Path(job["original_file_name"]).suffix.lower(),
                "chunk_index":i,**({'document_intelligence':chunk_understanding(analysis,spans[i][0],spans[i][0]+len(t),t)} if analysis else {}),"sha256":job["expected_sha256"],"index_state":"Superseded" if compilation else "Active",
                **({'compilation_revision':compilation} if compilation else {}),**source_location(spans[i][0],spans[i][0]+len(t)),
                "application_id":src.get("applicationId"),"vendor_id":src.get("vendorId"),"equipment_id":src.get("equipmentId"),**extra,
                **({'compilation_revision':compilation,'index_state':'Superseded'} if compilation else {})})
            for i,(t,v) in enumerate(zip(chunks,vectors))]
        if points:self.client.upsert(collection_name=self.collection,points=points,wait=True)
        return {"collection":self.collection,"pointCount":len(points),"indexId":self.collection+"/"+str(job["event_id"]),
                **({'pointIds':[str(x.id) for x in points],'embeddedChunks':len(missing),'reusedChunks':len(chunks)-len(missing)} if compilation else {})}
    def delete(self,job):
        self.client.delete(self.collection,points_selector=self.flt(job["source_entity_id"],job["document_id"],job["version"]),wait=True)
    def set_state(self,document_id,version,sha256,state):
        """Mark the points of an older document version (a replacement completed). Not searchable as current once Superseded."""
        from qdrant_client.models import FieldCondition,Filter,MatchValue
        must=[FieldCondition(key="document_id",match=MatchValue(value=str(document_id))),
              FieldCondition(key="document_version",match=MatchValue(value=int(version))),
              FieldCondition(key="sha256",match=MatchValue(value=sha256))]
        payload={"index_state":state,**({"superseded_at":datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")} if state=="Superseded" else {})}
        self.client.set_payload(self.collection,payload=payload,points=Filter(must=must),wait=True)
        # A Test Report written through v1 carries document_id / document_version only (no sha256 in its points).
        for collection in self.extra_collections:
            try:
                self.client.set_payload(collection,payload=payload,wait=True,points=Filter(must=must[:2]))
                self.client.set_payload(collection,payload=payload,wait=True,points=Filter(must=[
                    FieldCondition(key='source_record_id',match=MatchValue(value=str(document_id)+':v'+str(version)))]))
            except Exception as exc:
                if "not found" not in str(exc).lower():raise
        # A version-less document-library file replaced through v2 is addressed by its file id.
        self.client.set_payload(self.collection,payload=payload,wait=True,
            points=Filter(must=[FieldCondition(key="document_file_id",match=MatchValue(value=str(document_id)))]))
    def apply_metadata(self,flt,payload):
        self.client.set_payload(self.collection,payload=payload,points=flt,wait=True)

def generic_report_ingest_enabled() -> bool:
    """Feature flag: compile non-registered TestReport PDFs/Excels via Stage 3A/3B/3C without fabricating km_test rows."""
    return os.getenv("KM_STAGE3_GENERIC_REPORT_INGEST", "0").strip().lower() in {"1", "true", "yes", "on"}


class V2Pipeline:
    def __init__(self,settings,repository,client,qdrant_writer,parser=None,semantic=None,images=None,reports=None,knowledge_writer=None):
        self.settings,self.repo,self.client,self.qdrant=settings,repository,client,qdrant_writer
        self.knowledge_writer=knowledge_writer
        self.parser=parser or V2Parser(settings)
        self.semantic=semantic
        self.images=images # image_reader.ImageReader; without it an image still ends Failed UNSUPPORTED_FORMAT
        self.reports=reports
    def run(self,job):
        try:
            if job['source_type']=='TestReport' and self.reports is not None:
                from .report_publication import store_scope
                with store_scope(self.repo.connect,job['document_id'],job['version']):self._run(job)
            else:self._run(job)
        except LeaseLost:
            if self.repo.file_deleted_job(job):self.discard(job)
            raise
        except IntegrationError as e:raise renamed(e) from None
    def _run(self,job):
        s=self.settings
        suffix=Path(job["original_file_name"]).suffix.lower()
        report=job['source_type']=='TestReport'
        if report and self.reports is None:
            raise IntegrationError('REPORT_STORES_UNAVAILABLE','Report replacement requires the configured graph and numeric stores',True)
        from .access_policy import require_processing_policy
        policy_check=lambda:require_processing_policy(job,enforce=True)
        policy_check()
        if job["file_size_bytes"]>s.max_file_size:raise IntegrationError("FILE_TOO_LARGE","File exceeds the size KM accepts ("+str(s.max_file_size)+" bytes)")
        if suffix in IMAGE_SUFFIXES and (self.images is None or not self.images.available):
            raise IntegrationError("UNSUPPORTED_FORMAT","Image content cannot be analysed: OCR and vision are not enabled in this KM")
        if suffix not in PARSEABLE and suffix not in IMAGE_SUFFIXES:raise IntegrationError("UNSUPPORTED_FORMAT","File format "+(suffix or "(no extension)")+" cannot be analysed")
        root=v2_dir(s.storage_root,job["event_id"])
        path=root/("source-"+str(job["lease_token"])+suffix)
        self.repo.phase_job(job,"Downloading")
        digest=self.client.download_v2(job,path)
        if digest!=job['expected_sha256']:raise IntegrationError('SHA256_MISMATCH','Downloaded source digest differs from the event')
        self.repo.set_hash_job(job,digest)
        self.repo.phase_job(job,"Validating")
        validate_v2_file(path,suffix,job["original_file_name"],s)
        from src.egress_governance import classify_source_egress, egress_metadata_fields, local_only_egress_scope
        from contextlib import nullcontext
        initial_policy=policy_check()
        egress=classify_source_egress(
            source_type=job.get("source_type"),
            document_id=str(job.get("document_id") or ""),
            access_scope=(initial_policy.get("accessScope") if isinstance(initial_policy,dict) else None),
            owning_department=(initial_policy.get("owningDepartment") if isinstance(initial_policy,dict) else None),
            filename=job.get("original_file_name"),
        )
        self.repo.phase_job(job,"Parsing")
        method,ocr_used,reading_warnings="Text",False,[]
        scope_cm=(lambda: local_only_egress_scope("v2_ingest",sources=[str(job.get("document_id") or "")])) if egress["local_only"] else nullcontext
        with scope_cm():
            if suffix in IMAGE_SUFFIXES:
                reading=self.images.read(path,root)
                method,ocr_used,reading_warnings=reading.method,reading.ocr_used,reading.warnings
                extraction=normalize(Extraction(text=reading.text),job,())
            else:
                parsed=self.parser.parse(path,suffix)
                if suffix==".pdf":
                    parsed,pdf_ocr_warning,pdf_ocr_used=pdf_ocr.apply(parsed,path,root,self.images)
                    if pdf_ocr_used:method,ocr_used,reading_warnings="Mixed",True,[*reading_warnings,pdf_ocr_warning]
                extraction=normalize(parsed,job,())
        # Sticky re-classification after text extraction (e.g., explicit CONFIDENTIAL notice inside document)
        egress=classify_source_egress(
            source_type=job.get("source_type"),
            document_id=str(job.get("document_id") or ""),
            access_scope=(initial_policy.get("accessScope") if isinstance(initial_policy,dict) else None),
            owning_department=(initial_policy.get("owningDepartment") if isinstance(initial_policy,dict) else None),
            filename=job.get("original_file_name"),
            content_sample=extraction.text[:4000],
            existing_local_only=egress["local_only"],
            existing_egress_policy=egress["egress_policy"],
        )
        egress_meta=egress_metadata_fields(egress)
        job["_egress_metadata"]=egress_meta
        # Spec v1.4.1 C.4: Completed means something was parsed and indexed. A file with no extractable text (a scan, an empty sheet) is not.
        if not extraction.text.strip():raise IntegrationError("EMPTY_EXTRACTION","No text could be extracted from the document; nothing was indexed")
        package=lineage=None
        generic_report=False
        if report:
            from .v2_reports import prepare
            try:
                package,extraction,lineage=prepare(path,extraction,job,policy_check())
            except IntegrationError as exc:
                if exc.code in {"PDF_REPORT_TEMPLATE_UNSUPPORTED","REPORT_TEMPLATE_UNSUPPORTED"} and generic_report_ingest_enabled():
                    generic_report=True
                    package=None
                    lineage={"sourceSystem":"CSIT","documentId":str(job["document_id"]),"version":int(job["version"]),
                             "sourceType":"TestReport","sourceEntityId":str(job["source_entity_id"])}
                    reading_warnings=[*reading_warnings,"REPORT_TEMPLATE_GENERIC_COMPILED"]
                else:
                    raise
        multimodal_evidence=None
        from src.multimodal_evidence import stage3c_multimodal_enabled
        if stage3c_multimodal_enabled() and suffix==".pdf":
            from src.multimodal_evidence import extract_document_multimodal_evidence, make_vision_adapter, render_multimodal_blocks, ScopedMultimodalCache
            mm_scope=(lambda: local_only_egress_scope("v2_multimodal",sources=[str(job.get("document_id") or "")])) if egress["local_only"] else nullcontext
            with mm_scope():
                v_adapter,v_meta=make_vision_adapter(provider="ollama_local") if egress["local_only"] else make_vision_adapter()
                acl_pol=policy_check()
                acl_hash=(acl_pol.get("policyHash") if isinstance(acl_pol,dict) else None) or str(job.get("expected_sha256") or "")
                mm_cache=ScopedMultimodalCache(root/".multimodal-cache")
                multimodal_evidence=extract_document_multimodal_evidence(
                    source_file=path,
                    native_text=extraction.text,
                    source_version={"document_id":str(job["document_id"]),"version":int(job["version"]),
                                    "source_type":job["source_type"],"source_entity_id":str(job["source_entity_id"]),
                                    "source_digest":str(job["expected_sha256"])},
                    vision_adapter=v_adapter,
                    vision_meta=v_meta,
                    cache=mm_cache,
                    acl_scope_hash=str(acl_hash),
                )
                merged_text,mm_locs=render_multimodal_blocks(extraction.text,multimodal_evidence)
                if mm_locs:
                    extraction=extraction.model_copy(update={"text":merged_text,"locations":[*extraction.locations,*mm_locs]})
        semantic=None
        if self.semantic and extraction.text.strip():
            policy_check()
            self.repo.phase_job(job,"Extracting")
            sem_scope=(lambda: local_only_egress_scope("v2_semantic",sources=[str(job.get("document_id") or "")])) if egress["local_only"] else nullcontext
            with sem_scope():
                semantic=self.semantic(extraction.text)
        from .pipeline import enrich_extraction
        extraction=enrich_extraction(extraction,semantic,job=job,multimodal_evidence=multimodal_evidence)
        job['_document_intelligence']=extraction.intelligence
        self.repo.phase_job(job,"Storage")
        stored=root/"normalized.json"
        temporary=root/('normalized-'+str(job['lease_token'])+'.tmp')
        try:
            with temporary.open('w',encoding='utf-8') as artifact:
                json.dump({"documentId":str(job["document_id"]),"eventId":str(job["event_id"]),"parserVersion":PARSER_VERSION,
                    **egress_meta,
                    "extraction":extraction.model_dump(mode="json"),
                    **({"reportPackage":package} if (report and package is not None) else {}),
                    **({"reportMode":"generic_non_registered_template"} if generic_report else {})},artifact,ensure_ascii=False,sort_keys=True)
                artifact.flush();os.fsync(artifact.fileno())
            temporary.replace(stored)
            if hasattr(os,'O_DIRECTORY'):
                directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
                try:os.fsync(directory)
                finally:os.close(directory)
        finally:temporary.unlink(missing_ok=True)
        references={'Storage':{'artifact':str(stored)}}
        if report:
            try:
                if generic_report:
                    self.repo.phase_job(job,'Timescale');policy_check()
                    references['Timescale']={'status':'generic_non_registered_template','rows':0,'table':'none'}
                    self.repo.checkpoint_job(job,'Timescale',references['Timescale'])
                    graph_target=self.reports.graph if self.reports is not None else self.knowledge_writer
                    self.repo.phase_job(job,'Neo4j');policy_check()
                    references['Neo4j']=graph_target.write((extraction.entities,extraction.relations),lineage,job)
                    self.repo.checkpoint_job(job,'Neo4j',references['Neo4j'])
                else:
                    for phase,write in [('Timescale',lambda:self.reports.numeric(package)),
                                        ('Neo4j',lambda:self.reports.graph.write((extraction.entities,extraction.relations),lineage,job))]:
                        self.repo.phase_job(job,phase);policy_check()
                        references[phase]=write()
                        self.repo.checkpoint_job(job,phase,references[phase])
            except (IntegrationError,LeaseLost):raise
            except Exception:raise IntegrationError('STORAGE_UNAVAILABLE','Report staging store unavailable',True) from None
        self.repo.phase_job(job,"Qdrant")
        policy=policy_check()
        overrides={**self.repo.overrides_job(job),**egress_meta}
        if report:
            if generic_report:
                overrides={**overrides,'document_type':'TestReport','report_mode':'generic_non_registered_template'}
            else:
                overrides={**overrides,'document_type':'TestReport','dut_model':package['test_run']['dut_model'],
                           'test_items':list(dict.fromkeys(r['item_label'] for r in package['results']))}
        if policy:overrides={**overrides,"access_policy":policy,"permission_version":policy["permissionVersion"],"policy_hash":policy["policyHash"]}
        try:
            indexed=self.qdrant.write(extraction.text,job,overrides,semantic)
            indexed_at=datetime.now(timezone.utc) # the upsert used wait=True: the points are durable now
        except IntegrationError:raise
        except Exception:raise IntegrationError("STORAGE_UNAVAILABLE","Vector index unavailable",True) from None
        self.repo.checkpoint_job(job,"Qdrant",indexed)
        references['Qdrant']=indexed
        if not report and self.knowledge_writer is not None:
            policy_check()
            source={'sourceSystem':'CSIT','documentId':str(job['document_id']),'version':job['version'],
                    'sourceType':job['source_type'],'sourceEntityId':str(job['source_entity_id'])}
            self.repo.phase_job(job,'Neo4j')
            references['Neo4j']=self.knowledge_writer.write((extraction.entities,extraction.relations),source,job)

        result=build_result_v2(job,extraction,suffix,path,semantic,indexed["indexId"],indexed["pointCount"],indexed_at,reading_warnings,method,ocr_used)
        if report and package is not None:
            result['sourceSpecific'].update(testCaseIds=list(dict.fromkeys(r['test_case_id'] for r in package['results'])),
                testItems=package['results'],measurements=package['measurements'],passFail=package['test_run'].get('overall_result'),
                evidenceLocations=[{'sheet':m['source_sheet'],'cellRange':m['source_cell_range']} for m in package['measurements']])
            validate_result_v2(result)
        policy_check()
        self.repo.finish_job(job,result,references)
    def discard(self,job):
        try:self.qdrant.delete(job)
        except Exception:pass
        if job['source_type']=='TestReport' and self.reports is not None:
            self.reports.discard(job)
        if job['source_type']!='TestReport' and self.knowledge_writer is not None:
            self.knowledge_writer.delete_source({'sourceSystem':'CSIT','documentId':str(job['document_id']),'version':job['version']})
        shutil.rmtree(v2_dir(self.settings.storage_root,job["event_id"]),ignore_errors=True)
    def reconcile_supersede(self):
        """After a replacement is Completed (never before): retire the older version's index. Idempotent, retried until done."""
        job=self.repo.next_supersede()
        if not job:return False
        old=job["request_payload"]["supersedes"]
        self.qdrant.set_state(old["oldDocumentId"],old["oldVersion"],old["oldSha256"],"Superseded")
        if job['source_type']=='TestReport':
            if self.reports is None:raise IntegrationError('REPORT_STORES_UNAVAILABLE','Report cleanup stores unavailable',True)
            self.reports.retire(old)
        self.repo.retire_old(job)
        self.repo.supersede_done(job)
        return True
