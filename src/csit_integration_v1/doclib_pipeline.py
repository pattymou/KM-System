"""Document-library ingestion: download + SHA256 -> parse -> index -> Completed.result (spec v1.3 sections 4 and 5)."""
import hashlib,json,shutil,uuid
from datetime import datetime,timezone
from pathlib import Path
from .embedding_text import embedding_text
from . import pdf_ocr
from .errors import IntegrationError,LeaseLost
from .pipeline import FORMAT_MIME,validate_file,normalize,stable_id
from .v2_pipeline import V2Parser,validate_v2_file
from .doclib_metadata import build_result
from .doclib_metadata import zone_fields

PARSER_VERSION="km-csit-doclib-parser-v1"
# Slides and Markdown are read like the v2 route reads them (seminar handouts, lab posters and environment decks are mostly .pptx); the other types keep the v1 checks.
EXTRA_SUFFIXES=(".md",".pptx",".patch",".diff")

def doclib_dir(root,csit_job_id):
    return Path(root)/"doclib"/str(csit_job_id)

class DocLibQdrantWriter:
    """Chunks go to Qdrant stamped with the exact source identity so a deletion can remove only this document."""
    def __init__(self,client,collection,embedder,chunk_size):
        self.client,self.collection,self.embedder,self.chunk_size=client,collection,embedder,chunk_size
    def ensure_index(self):
        from qdrant_client.models import PayloadSchemaType
        for field in ("document_file_id","csit_job_id","source_type","zone_id","topic_zone"):
            try:self.client.create_payload_index(self.collection,field,field_schema=PayloadSchemaType.KEYWORD)
            except Exception:pass # already present or collection not yet created
    def flt(self,document_file_id):
        from qdrant_client.models import FieldCondition,Filter,MatchValue
        return Filter(must=[FieldCondition(key="document_file_id",match=MatchValue(value=str(document_file_id)))])
    def write(self,text,job,semantic=None):
        from qdrant_client.models import PointStruct
        fid=str(job["document_file_id"])
        spans=[(i,text[i:i+self.chunk_size]) for i in range(0,len(text),self.chunk_size) if text[i:i+self.chunk_size].strip()]
        chunks=[value for _,value in spans]
        vectors=self.embedder([embedding_text(c) for c in chunks])
        if len(vectors)!=len(chunks):raise IntegrationError("EMBEDDING_INVALID","Embedding result shape invalid")
        cls=(job["request_payload"].get("classification") or {})
        names={k:(v or {}).get("name") for k,v in cls.items() if isinstance(v,dict) or v is None}
        ids={k:(v or {}).get("id") for k,v in cls.items() if isinstance(v,dict) or v is None}      # CSIT's own classification ids, kept as sent
        from .doclib_metadata import classification_payload
        browse=classification_payload(semantic,text)
        # Re-ingest of the same file replaces its points instead of accumulating stale ones.
        self.client.delete(self.collection,points_selector=self.flt(fid),wait=True)
        from src.document_intelligence import chunk_understanding
        analysis=job.get('_document_intelligence')
        egress_meta=job.get('_egress_metadata') if isinstance(job.get('_egress_metadata'),dict) else {}
        points=[PointStruct(id=stable_id("CSIT","DocumentLibraryFile",fid,job["expected_sha256"],"chunk",i),vector=v,
            payload={"content":t,"source_system":"CSIT","source_type":"DocumentLibraryFile","document_file_id":fid,
                "csit_job_id":str(job["csit_job_id"]),"doc_name":job["original_file_name"],"source_name":job["original_file_name"],
                "source_ext":Path(job["original_file_name"]).suffix.lower(),"chunk_index":i,**({'document_intelligence':chunk_understanding(analysis,spans[i][0],spans[i][0]+len(t),t)} if analysis else {}),"sha256":job["expected_sha256"],
                "classification":names,"classification_ids":ids,**browse,**zone_fields("DocumentLibraryFile",names,semantic,text),**egress_meta}) for i,(t,v) in enumerate(zip(chunks,vectors))]
        if points:self.client.upsert(collection_name=self.collection,points=points,wait=True)
        return {"collection":self.collection,"pointCount":len(points),"indexId":self.collection+"/"+fid}
    def delete(self,document_file_id):
        self.client.delete(self.collection,points_selector=self.flt(document_file_id),wait=True)

class DocLibPipeline:
    def __init__(self,settings,repository,client,qdrant_writer,parser=None,semantic=None,knowledge_writer=None):
        self.settings,self.repo,self.client,self.qdrant=settings,repository,client,qdrant_writer
        self.knowledge_writer=knowledge_writer
        self.parser=parser or V2Parser(settings)
        self.semantic=semantic # text -> dict|None (see doclib_metadata.make_semantic_extractor)
    def run(self,job):
        from .access_policy import require_processing_policy
        require_processing_policy(job,"DocumentLibraryFile",enforce=True)
        s=self.settings
        root=doclib_dir(s.storage_root,job["csit_job_id"])
        suffix=Path(job["original_file_name"]).suffix.lower()
        if suffix not in FORMAT_MIME and suffix not in EXTRA_SUFFIXES:raise IntegrationError("UNSUPPORTED_DOCUMENT_FORMAT","Document format unsupported")
        path=root/("source-"+str(job["lease_token"])+suffix)
        self.repo.phase(job,"Downloading")
        digest=self.client.download_file(job,path)
        self.repo.set_hash(job,digest)
        self.repo.phase(job,"Validating")
        # CSIT's declared MIME is advisory here; the extension and the file signature decide.
        if suffix in EXTRA_SUFFIXES:validate_v2_file(path,suffix,job["original_file_name"],s)
        else:validate_file(path,{"file_name":job["original_file_name"],"content_type":FORMAT_MIME[suffix]},s)
        from src.egress_governance import classify_source_egress, egress_metadata_fields, local_only_egress_scope
        from contextlib import nullcontext
        initial_policy=require_processing_policy(job,"DocumentLibraryFile",enforce=True)
        egress=classify_source_egress(
            source_type="DocumentLibraryFile",
            document_id=str(job.get("document_file_id") or ""),
            access_scope=(initial_policy.get("accessScope") if isinstance(initial_policy,dict) else None),
            owning_department=(initial_policy.get("owningDepartment") if isinstance(initial_policy,dict) else None),
            filename=job.get("original_file_name"),
        )
        self.repo.phase(job,"Parsing")
        parse_scope=(lambda: local_only_egress_scope("doclib_ingest",sources=[str(job.get("document_file_id") or "")])) if egress["local_only"] else nullcontext
        with parse_scope():
            parsed=self.parser.parse(path,suffix)
            if suffix==".pdf":parsed,_pdf_ocr_warning,_pdf_ocr_used=pdf_ocr.apply(parsed,path,root)
        extraction=normalize(parsed,job,())
        egress=classify_source_egress(
            source_type="DocumentLibraryFile",
            document_id=str(job.get("document_file_id") or ""),
            access_scope=(initial_policy.get("accessScope") if isinstance(initial_policy,dict) else None),
            owning_department=(initial_policy.get("owningDepartment") if isinstance(initial_policy,dict) else None),
            filename=job.get("original_file_name"),
            content_sample=extraction.text[:4000],
            existing_local_only=egress["local_only"],
            existing_egress_policy=egress["egress_policy"],
        )
        egress_meta=egress_metadata_fields(egress)
        job["_egress_metadata"]=egress_meta
        if not extraction.text.strip():raise IntegrationError("EMPTY_EXTRACTION","No text could be extracted from the document")
        semantic=None
        if self.semantic:
            require_processing_policy(job,"DocumentLibraryFile",enforce=True)
            self.repo.phase(job,"Extracting")
            sem_scope=(lambda: local_only_egress_scope("doclib_semantic",sources=[str(job.get("document_file_id") or "")])) if egress["local_only"] else nullcontext
            with sem_scope():
                semantic=self.semantic(extraction.text)
        from .pipeline import enrich_extraction
        extraction=enrich_extraction(extraction,semantic,job=job)
        job['_document_intelligence']=extraction.intelligence
        self.repo.phase(job,"Storage")
        stored=root/"normalized.json"
        stored.write_text(json.dumps({"documentFileId":str(job["document_file_id"]),"csitJobId":str(job["csit_job_id"]),
            "parserVersion":PARSER_VERSION,**egress_meta,"extraction":extraction.model_dump(mode="json")},ensure_ascii=False,sort_keys=True),encoding="utf-8")
        self.repo.phase(job,"Qdrant")
        require_processing_policy(job,"DocumentLibraryFile",enforce=True)
        try:
            indexed=self.qdrant.write(extraction.text,job,semantic)
            indexed_at=datetime.now(timezone.utc) # Qdrant upsert used wait=True: the points are durable now.
        except IntegrationError:raise
        except Exception:raise IntegrationError("STORAGE_UNAVAILABLE","Vector index unavailable",True) from None
        self.repo.checkpoint(job,"Qdrant",indexed)
        references={'Storage':{'artifact':str(stored)},'Qdrant':indexed}
        if self.knowledge_writer is not None:
            require_processing_policy(job,'DocumentLibraryFile',enforce=True)
            self.repo.phase(job,'Neo4j')
            source={'sourceSystem':'CSIT','documentId':str(job['document_file_id']),'version':1,'sourceType':'DocumentLibraryFile'}
            references['Neo4j']=self.knowledge_writer.write((extraction.entities,extraction.relations),source,job)
        result=build_result({"content_type":job["content_type"]},extraction,suffix,path,semantic,indexed["indexId"],indexed["pointCount"],indexed_at)
        try:
            self.repo.finish(job,result,references)
        except LeaseLost:
            # Deleted while we worked: leave nothing behind. A superseded lease must not touch the new owner's data.
            if self.repo.file_deleted(job["document_file_id"]):self.discard(job)
            raise
    def discard(self,job):
        try:self.qdrant.delete(job["document_file_id"])
        except Exception:pass
        if self.knowledge_writer is not None:
            self.knowledge_writer.delete_source({'sourceSystem':'CSIT','documentId':str(job['document_file_id']),'version':1})
        shutil.rmtree(doclib_dir(self.settings.storage_root,job["csit_job_id"]),ignore_errors=True)
