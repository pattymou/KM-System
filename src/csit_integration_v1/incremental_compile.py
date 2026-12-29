"""Prepare bounded compile revisions without touching live indexes or callbacks.

The existing normalized artifact is immutable input. Publication to the three
stores is deliberately not implied by preparing a revision: old knowledge stays
available until a separate, authorized publication has verified all receipts.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path

from src.document_tables import EXTRACTION_VERSION
from .pipeline import Extraction, enrich_extraction


def stage3a_reconcile_enabled() -> bool:
    """Feature flag for Stage 3A deep document_intelligence & 4-store reconciliation (default OFF)."""
    return os.getenv('KM_STAGE3A_COMPILE_RECONCILE', '0').strip().lower() in {'1', 'true', 'yes', 'on'}


def _digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _atomic(path, value):
    temporary=path.with_name('.'+path.name+'.'+uuid.uuid4().hex)
    try:
        with temporary.open('x',encoding='utf-8') as stream:
            os.chmod(temporary,0o600)
            json.dump(value,stream,ensure_ascii=False,sort_keys=True)
            stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path)
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:temporary.unlink(missing_ok=True)


def _read_revision(path):
    data=json.loads(Path(path).read_bytes())
    identity=data['identity']
    if (_digest(identity)!=data.get('revision') or _digest(data['extraction'])!=data.get('payload_digest') or
        (data.get('reportPackage') and _digest(data['reportPackage'])!=data.get('package_digest'))):
        raise ValueError('COMPILE_REVISION_INTEGRITY_FAILED')
    compiled=(data['extraction'].get('intelligence') or {}).get('compiled') or {}
    if compiled.get('source')!=identity['source'] or compiled.get('source_digest')!=identity['source_digest']:
        raise ValueError('COMPILE_SOURCE_VERSION_MISMATCH')
    return data


def prepare_revision(artifact, destination, job, authorize, source_file=None, *, vision_adapter=None, vision_meta=None, multimodal_budget=None):
    """One explicit source/version per call; fresh ACL before reads and commit.

    No glob, batch scheduler, embedding, model, DB write or active-pointer update.
    A crash can leave only an uncommitted temp file; retry has a stable revision
    identity and validates the complete stored output rather than trusting a name.
    """
    from src.multimodal_evidence import stage3c_multimodal_enabled, STAGE3C_MULTIMODAL_VERSION
    from src.egress_governance import classify_source_egress, egress_metadata_fields, local_only_egress_scope
    from contextlib import nullcontext
    source_policy=authorize(job)
    path=Path(artifact);raw=path.read_bytes();original_digest=hashlib.sha256(raw).hexdigest()
    original=json.loads(raw)
    report_package=original.get('reportPackage')
    extraction=Extraction.model_validate(original['extraction'])
    compiled=(extraction.intelligence or {}).get('compiled') or {}
    ref={'document_id':str(job.get('document_id') or job.get('document_file_id')),
         'version':int(job.get('version') or 1),
         'source_type':job.get('source_type') or ('DocumentLibraryFile' if job.get('document_file_id') else 'TestReport'),
         'source_entity_id':str(job['source_entity_id']) if job.get('source_entity_id') else None}
    egress=classify_source_egress(
        source_type=ref['source_type'],
        document_id=ref['document_id'],
        access_scope=(source_policy.get('accessScope') if isinstance(source_policy,dict) else None),
        owning_department=(source_policy.get('owningDepartment') if isinstance(source_policy,dict) else None),
        filename=job.get('original_file_name') or job.get('file_name'),
        content_sample=extraction.text[:4000],
        existing_local_only=original.get('local_only'),
        existing_egress_policy=original.get('egress_policy'),
    )
    egress_meta=egress_metadata_fields(egress)
    source_digest=job.get('expected_sha256') or job.get('content_sha256')
    if not source_digest or compiled.get('source')!=ref or compiled.get('source_digest')!=source_digest:
        raise ValueError('COMPILE_SOURCE_VERSION_MISMATCH')
    if source_file is not None and hashlib.sha256(Path(source_file).read_bytes()).hexdigest()!=source_digest:
        raise ValueError('COMPILE_SOURCE_DIGEST_MISMATCH')
    if source_file is not None and ref['source_type']=='TestReport' and not isinstance(source_policy,dict):
        raise ValueError('COMPILE_REPORT_ADAPTER_REQUIRED')
    use_stage3c=stage3c_multimodal_enabled() and source_file is not None and Path(source_file).suffix.lower() in {
        '.pdf','.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp'}
    identity={'source':ref,'source_digest':source_digest,'artifact_digest':original_digest,'extraction_version':EXTRACTION_VERSION,
              'reparsed':source_file is not None,**({'report_input_digest':_digest(report_package)} if report_package else {}),
              **({'multimodal_version':STAGE3C_MULTIMODAL_VERSION} if use_stage3c else {})}
    revision=_digest(identity)
    directory=Path(destination);directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    output=directory/(revision+'.json')
    if output.exists():
        stored=_read_revision(output)
        if stored.get('identity')!=identity or stored.get('payload_digest')!=_digest(stored.get('extraction')):
            raise ValueError('COMPILE_REVISION_INTEGRITY_FAILED')
        authorize(job)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=original_digest or (source_file is not None and hashlib.sha256(Path(source_file).read_bytes()).hexdigest()!=source_digest):
            raise ValueError('COMPILE_SOURCE_CHANGED')
        return {'revision':revision,'status':'PREPARED','artifact':str(output),'reused':True,'published':False}
    # Existing compiled graph additions are regenerated, not appended repeatedly.
    roots=[x.key for x in extraction.entities if x.key.lstrip('_')=='understanding:document' and x.kind=='Document' and x.name=='來源文件']
    if len(roots)>1:raise ValueError('COMPILE_GRAPH_BASE_AMBIGUOUS')
    generated=set()
    if roots:
        prefix=roots[0][:-len('document')];old=extraction.intelligence or {}
        generated={roots[0]}
        generated.update(prefix+'section:'+x['id'] for x in old.get('sections',[]))
        generated.update(prefix+'fact:'+x['id'] for x in old.get('observations',[]))
        generated.update(prefix+'quoted:'+str(i)+':'+side for i,_ in enumerate(old.get('relations',[])) for side in ('source','target'))
        generated.update(prefix+'property:'+str(i) for i,_ in enumerate(old.get('engineering_tables',{}).get('records',[])))
    base=extraction.model_copy(update={'entities':[x for x in extraction.entities if x.key not in generated],
                                       'relations':[x for x in extraction.relations if x.source not in generated and x.target not in generated]})
    multimodal_evidence=None
    if source_file is not None:
        from .pipeline import Parser, normalize
        file=Path(source_file)
        suffix=file.suffix.lower()
        if suffix in {'.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp'}:
            base=Extraction(text='')
        else:
            base=normalize(Parser().parse(file,suffix),job,())
        if use_stage3c:
            from src.multimodal_evidence import (
                extract_document_multimodal_evidence,
                make_vision_adapter,
                render_multimodal_blocks,
                ScopedMultimodalCache,
            )
            mm_scope=(lambda: local_only_egress_scope('compile_multimodal',sources=[ref['document_id']])) if egress['local_only'] else nullcontext
            with mm_scope():
                v_adapter,v_meta=(vision_adapter,vision_meta) if vision_adapter is not None else (make_vision_adapter(provider='ollama_local') if egress['local_only'] else make_vision_adapter())
                acl_hash=(source_policy.get('policyHash') if isinstance(source_policy,dict) else None) or _digest(source_policy or ref)
                mm_cache=ScopedMultimodalCache(directory/'.multimodal-cache')
                multimodal_evidence=extract_document_multimodal_evidence(
                    source_file=file,
                    native_text=base.text,
                    source_version={**ref,'source_digest':source_digest},
                    vision_adapter=v_adapter,
                    vision_meta=v_meta,
                    budget=multimodal_budget,
                    cache=mm_cache,
                    acl_scope_hash=str(acl_hash),
                )
            merged_text,mm_locs=render_multimodal_blocks(base.text,multimodal_evidence)
            if mm_locs:
                base=base.model_copy(update={'text':merged_text,'locations':[*base.locations,*mm_locs]})
        if ref['source_type']=='TestReport':
            from .v2_reports import prepare
            from .errors import IntegrationError
            from .v2_pipeline import generic_report_ingest_enabled
            bridge={**job,'original_file_name':job.get('original_file_name') or job['file_name'],
                    'source_entity_id':job.get('source_entity_id'),
                    'request_payload':{**job['request_payload'],'occurredAt':job['request_payload'].get('occurredAt') or job['request_payload']['committedAt']}}
            try:
                report_package,base,_=prepare(file,base,bridge,source_policy)
            except IntegrationError as exc:
                if exc.code in {'PDF_REPORT_TEMPLATE_UNSUPPORTED','REPORT_TEMPLATE_UNSUPPORTED'} and generic_report_ingest_enabled():
                    report_package=None
                else:
                    raise
    egress=classify_source_egress(
        source_type=ref['source_type'],
        document_id=ref['document_id'],
        access_scope=(source_policy.get('accessScope') if isinstance(source_policy,dict) else None),
        owning_department=(source_policy.get('owningDepartment') if isinstance(source_policy,dict) else None),
        filename=job.get('original_file_name') or job.get('file_name'),
        content_sample=base.text[:4000],
        existing_local_only=egress['local_only'],
        existing_egress_policy=egress['egress_policy'],
    )
    egress_meta=egress_metadata_fields(egress)
    updated=enrich_extraction(base,job=job,multimodal_evidence=multimodal_evidence).model_dump(mode='json')
    result={'identity':identity,'revision':revision,'status':'PREPARED','published':False,
            **egress_meta,
            'previous_compiled':compiled,'extraction':updated,'payload_digest':_digest(updated)}
    if report_package:result.update(reportPackage=report_package,package_digest=_digest(report_package))
    authorize(job)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=original_digest:raise ValueError('COMPILE_SOURCE_CHANGED')
    if source_file is not None and hashlib.sha256(Path(source_file).read_bytes()).hexdigest()!=source_digest:
        raise ValueError('COMPILE_SOURCE_CHANGED')
    _atomic(output,result)
    return {'revision':revision,'status':'PREPARED','artifact':str(output),'reused':False,'published':False}


def _save_checkpoint(connect, binding, phase, value):
    from psycopg.types.json import Jsonb
    table,column,key,_=binding
    with connect() as c:
        c.execute(f'''INSERT INTO {table}({column},phase,result) VALUES(%s,%s,%s)
            ON CONFLICT({column},phase) DO UPDATE SET result=excluded.result,completed_at=clock_timestamp()''',
            (key,phase,Jsonb(value)))


def publish_revision(artifact, job, authorize, connect, stores):
    """Resume existing checkpoints, then atomically publish ONE verified generation.

    All store writes are immutable shadow generations. The old reader ignores
    them; the new reader selects only the checkpoint's committed generation.
    No event, permission, source version, callback or active store is invented.
    """
    from src.csit_access import ResourceRef
    from .report_publication import compilation_binding,compile_checkpoint,COMPILE_ACTIVE,compile_ready
    authorize(job)
    data=_read_revision(artifact);identity=data['identity'];revision=data['revision']
    ref=ResourceRef(**identity['source'])
    expected={'document_id':str(job.get('document_id') or job.get('document_file_id')),'version':int(job.get('version') or 1),
              'source_type':job.get('source_type') or ('DocumentLibraryFile' if job.get('document_file_id') else 'TestReport'),'source_entity_id':str(job['source_entity_id']) if job.get('source_entity_id') else None}
    if identity['source']!=expected or identity['source_digest']!=(job.get('expected_sha256') or job.get('content_sha256')):
        raise ValueError('COMPILE_SOURCE_VERSION_MISMATCH')
    # Same advisory lock used by the existing verified deletion/publication path.
    with connect() as lock:
        lock.execute("SET LOCAL lock_timeout='10s'")
        lock.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(f'km-report-write:{ref.document_id}:{ref.version}',))
        binding=compilation_binding(lock,ref)
        if not binding or binding[3]!=identity['source_digest']:raise ValueError('COMPILE_COMPLETED_SOURCE_REQUIRED')
        if str(job.get(binding[1]))!=binding[2]:raise ValueError('COMPILE_JOB_IDENTITY_MISMATCH')
        active=compile_checkpoint(lock,binding,COMPILE_ACTIVE)
        state=compile_checkpoint(lock,binding,'Compile:'+revision) or {'revision':revision,'stores':{}}
        if active and not compile_ready(active):raise ValueError('COMPILE_PUBLICATION_INVALID')
        if active and active['revision']==revision:
            for name in ('Storage','Timescale','Neo4j','Qdrant'):stores.verify(name,active['stores'][name],data,job)
            authorize(job)
            if compilation_binding(lock,ref)!=binding:raise ValueError('COMPILE_SOURCE_CHANGED')
            return {**active,'published':True,'reused':True}
        try:
            for name in ('Storage','Timescale','Neo4j','Qdrant'):
                authorize(job)
                receipt=state['stores'].get(name)
                if receipt:
                    stores.verify(name,receipt,data,job)
                else:
                    receipt=stores.write(name,data,job,str(artifact))
                    stores.verify(name,receipt,data,job)
                    state['stores'][name]=receipt
                    _save_checkpoint(connect,binding,'Compile:'+revision,{**state,'status':'STAGING'})
            authorize(job)
            if compilation_binding(lock,ref)!=binding:raise ValueError('COMPILE_SOURCE_CHANGED')
            # The single visibility transaction is after durable read-back of
            # every store. A process crash before it leaves the old pointer.
            published={**state,'status':'PUBLISHED','source_digest':identity['source_digest'],'previous':active}
            if not compile_ready(published):raise ValueError('COMPILE_STORES_INCOMPLETE')
            from psycopg.types.json import Jsonb
            table,column,key,_=binding
            lock.execute(f'''INSERT INTO {table}({column},phase,result) VALUES(%s,%s,%s)
                ON CONFLICT({column},phase) DO UPDATE SET result=excluded.result,completed_at=clock_timestamp()''',
                (key,COMPILE_ACTIVE,Jsonb(published)))
        except Exception:
            _save_checkpoint(connect,binding,'Compile:'+revision,{**state,'status':'STAGING_FAILED'})
            raise
    return {**published,'published':True,'reused':False}


def rollback_revision(ref, expected_revision, job, authorize, connect, stores):
    """Restore the retained previous pointer; never rewrite or delete knowledge."""
    from .report_publication import compilation_binding,compile_checkpoint,COMPILE_ACTIVE,compile_ready
    from psycopg.types.json import Jsonb
    if (str(job.get('document_id') or job.get('document_file_id'))!=ref.document_id or int(job.get('version') or 1)!=ref.version or
        (job.get('source_type') or ('DocumentLibraryFile' if job.get('document_file_id') else 'TestReport'))!=ref.source_type or
        (str(job['source_entity_id']) if job.get('source_entity_id') else None)!=ref.source_entity_id):
        raise ValueError('COMPILE_SOURCE_VERSION_MISMATCH')
    authorize(job)
    with connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(f'km-report-write:{ref.document_id}:{ref.version}',))
        binding=compilation_binding(c,ref)
        if not binding:raise ValueError('COMPILE_COMPLETED_SOURCE_REQUIRED')
        if str(job.get(binding[1]))!=binding[2]:raise ValueError('COMPILE_JOB_IDENTITY_MISMATCH')
        active=compile_checkpoint(c,binding,COMPILE_ACTIVE)
        if not active or active['revision']!=expected_revision:raise ValueError('COMPILE_GENERATION_CHANGED')
        previous=active.get('previous')
        if previous:
            if not compile_ready(previous) or previous.get('source_digest')!=binding[3]:raise ValueError('COMPILE_PREDECESSOR_INVALID')
            data=_read_revision(previous['stores']['Storage']['artifact'])
            if data['revision']!=previous['revision']:raise ValueError('COMPILE_PREDECESSOR_INVALID')
            for name in ('Storage','Timescale','Neo4j','Qdrant'):stores.verify(name,previous['stores'][name],data,job)
        authorize(job)
        if compilation_binding(c,ref)!=binding:raise ValueError('COMPILE_SOURCE_CHANGED')
        table,column,key,_=binding
        if previous:c.execute(f'UPDATE {table} SET result=%s WHERE {column}=%s AND phase=%s',(Jsonb(previous),key,COMPILE_ACTIVE))
        else:c.execute(f'DELETE FROM {table} WHERE {column}=%s AND phase=%s',(key,COMPILE_ACTIVE))
    return {'status':'ROLLED_BACK','revision':previous['revision'] if previous else None}


def reconcile_revision(ref, job, authorize, connect, stores):
    """Read-only 4-store reconciliation for an active compiled generation (Feature Flag gated, default OFF)."""
    if not stage3a_reconcile_enabled():
        raise RuntimeError('STAGE3A_RECONCILE_DISABLED')
    from .report_publication import compilation_binding, compile_checkpoint, COMPILE_ACTIVE, compile_ready
    if (str(job.get('document_id') or job.get('document_file_id'))!=ref.document_id or int(job.get('version') or 1)!=ref.version or
        (job.get('source_type') or ('DocumentLibraryFile' if job.get('document_file_id') else 'TestReport'))!=ref.source_type or
        (str(job['source_entity_id']) if job.get('source_entity_id') else None)!=ref.source_entity_id):
        raise ValueError('COMPILE_SOURCE_VERSION_MISMATCH')
    authorize(job)
    with connect() as c:
        binding=compilation_binding(c,ref)
        if not binding:raise ValueError('COMPILE_COMPLETED_SOURCE_REQUIRED')
        if str(job.get(binding[1]))!=binding[2]:raise ValueError('COMPILE_JOB_IDENTITY_MISMATCH')
        active=compile_checkpoint(c,binding,COMPILE_ACTIVE)
        if not active or not compile_ready(active) or active.get('source_digest')!=binding[3]:
            raise ValueError('COMPILE_PUBLICATION_INVALID')
        data=_read_revision(active['stores']['Storage']['artifact'])
        if data['revision']!=active['revision']:raise ValueError('COMPILE_PUBLICATION_INVALID')
        for name in ('Storage','Timescale','Neo4j','Qdrant'):
            authorize(job)
            stores.verify(name,active['stores'][name],data,job)
        authorize(job)
        if compilation_binding(c,ref)!=binding:raise ValueError('COMPILE_SOURCE_CHANGED')
    intel=(data['extraction'].get('intelligence') or {})
    et=intel.get('engineering_tables') or {}
    se=et.get('structured_evidence') if isinstance(et.get('structured_evidence'),list) else None
    intel_summary={
        'sections':len(intel.get('sections',[])),
        'observations':len(intel.get('observations',[])),
        'properties':len(intel.get('properties',[])),
        'engineering_records':len(et.get('records',[])),
    }
    if se is not None:
        intel_summary['structured_evidence_resolved']=sum(1 for x in se if x.get('status')=='resolved')
        intel_summary['structured_evidence_unresolved']=sum(1 for x in se if x.get('status')=='unresolved')
    mm=intel.get('multimodal') if isinstance(intel.get('multimodal'),dict) else None
    if mm is not None:
        ms=mm.get('summary') or {}
        intel_summary['multimodal_ocr_candidates']=int(ms.get('ocr_candidates',0))
        intel_summary['multimodal_vision_descriptions']=int(ms.get('vision_descriptions',0))
        intel_summary['multimodal_unresolved']=int(ms.get('unresolved',0))
        intel_summary['multimodal_vision_calls']=int(ms.get('vision_calls',0))
        intel_summary['multimodal_cache_hits']=int(ms.get('cache_hits',0))
    return {
        'status':'RECONCILED',
        'revision':active['revision'],
        'source_digest':binding[3],
        'intelligence':intel_summary,
        'stores':{k:active['stores'][k] for k in ('Storage','Timescale','Neo4j','Qdrant')},
    }


class CompilationStores:
    """Small adapters over the existing graph, V2 vector and report writers."""
    def __init__(self, graph, vector, numeric_connect, *, overrides=None, reuse_vectors=None):
        from .writers import Neo4jWriter
        self.graph=Neo4jWriter(graph.driver,graph.database,identifiers={
            'CsitKnowledgeEntity':'CsitCompilationEntity','CsitKnowledgeRelation':'CsitCompilationRelation'},
            required_constraints=graph.required_constraints)
        self.vector,self.numeric_connect=vector,numeric_connect
        self.overrides,self.reuse_vectors=overrides or {},reuse_vectors or {}

    def _package(self,data):
        from copy import deepcopy
        pkg=deepcopy(data.get('reportPackage'))
        if not pkg:return None
        source=data['identity']['source'];prefix='compile:'+data['revision']+':'
        run=pkg['test_run']
        if (source['source_type']!='TestReport' or pkg['source']['checksum']!='sha256:'+data['identity']['source_digest'] or
            str(pkg['document']['document_version'])!=str(source['version']) or
            run.get('csit_id')!=source['document_id'] or run.get('source_record_id')!=source['document_id']+':v'+str(source['version'])):
            raise ValueError('COMPILE_NUMERIC_SOURCE_MISMATCH')
        pkg['document']['document_id']=prefix+pkg['document']['document_id']
        run.update(test_run_id=prefix+run['test_run_id'],source_record_id=prefix+run['source_record_id'])
        pkg['package_id']='PKG-COMPILE-'+data['revision'];pkg['policy']['publish_status']='superseded'
        return pkg

    def write(self,name,data,job,artifact):
        from .writers import graph_source
        revision=data['revision'];e=Extraction.model_validate(data['extraction']);source=data['identity']['source']
        lineage={'sourceSystem':'CSIT','documentId':source['document_id'],'version':source['version'],
                 'sourceType':source['source_type'],'sourceEntityId':source['source_entity_id'],'compilationRevision':revision}
        base={'revision':revision,'verified':True}
        egress_meta=({'egress_policy':data['egress_policy'],'local_only':bool(data.get('local_only')),
                      'egress_policy_version':data.get('egress_policy_version')} if 'egress_policy' in data else {})
        if name=='Storage':return {**base,'artifact':artifact,'digest':hashlib.sha256(Path(artifact).read_bytes()).hexdigest()}
        if name=='Neo4j':
            gjob={**job,**({'_egress_metadata':egress_meta} if egress_meta else {})}
            return {**base,**self.graph.write((e.entities,e.relations),lineage,gjob),'source':graph_source(lineage)}
        if name=='Qdrant':
            # Existing source metadata and ACL remain unchanged. Superseded is
            # deliberate: deployed old readers must ignore the shadow points.
            staged={**job,'_compile_revision':revision,'_document_intelligence':e.intelligence,'_reuse_vectors':self.reuse_vectors}
            result=self.vector.write(e.text,staged,{**self.overrides,**egress_meta})
            return {**base,**result}
        if name=='Timescale':
            pkg=self._package(data)
            if not pkg:
                if e.metrics:raise ValueError('COMPILE_NUMERIC_ADAPTER_REQUIRED')
                return {**base,'rows':0,'basis':'no_timestamped_or_registered_report_values'}
            from src.report_numeric.timescale import write_package
            with self.numeric_connect() as c:write_package(c,pkg,accept_source_errors=True,provision_schema=False,allow_csit_replace=False)
            return {**base,'testRunId':pkg['test_run']['test_run_id'],'rows':len(pkg['measurements'])}
        raise ValueError('COMPILE_STORE_INVALID')

    def verify(self,name,receipt,data,job):
        if receipt.get('revision')!=data['revision'] or receipt.get('verified') is not True:raise ValueError('COMPILE_RECEIPT_INVALID')
        if name=='Storage':
            if hashlib.sha256(Path(receipt['artifact']).read_bytes()).hexdigest()!=receipt['digest']:raise ValueError('COMPILE_ARTIFACT_CHANGED')
        elif name=='Neo4j':
            from .pipeline import stable_id
            from .writers import graph_source
            source=data['identity']['source'];e=Extraction.model_validate(data['extraction'])
            lineage={'sourceSystem':'CSIT','documentId':source['document_id'],'version':source['version'],
                     'sourceType':source['source_type'],'sourceEntityId':source['source_entity_id'],'compilationRevision':data['revision']}
            if receipt['source']!=graph_source(lineage):raise ValueError('COMPILE_GRAPH_SOURCE_MISMATCH')
            ids={x.key:stable_id(receipt['source'],'entity',x.key) for x in e.entities}
            with self.graph.driver.session(database=self.graph.database,default_access_mode='READ') as s:
                rows=[dict(r) for r in s.run('MATCH (n:CsitCompilationEntity|CsitCompilationRelation) WHERE n.sourceVersion=$source RETURN n.id AS id,n.kind AS kind,n.name AS name,n.lineage AS lineage,n.evidence AS evidence',source=receipt['source'])]
                links=[dict(r) for r in s.run('MATCH (a)-[:CSIT_RELATION_SOURCE]->(r:CsitCompilationRelation)-[:CSIT_RELATION_TARGET]->(b) WHERE r.sourceVersion=$source RETURN a.id AS a,r.id AS r,b.id AS b',source=receipt['source'])]
            expected=[{'id':ids[x.key],'kind':x.kind,'name':x.name,'lineage':lineage,'evidence':x.evidence or None} for x in e.entities]
            expected_links=[]
            for r in e.relations:
                key=stable_id(receipt['source'],'relation',r.source,r.kind,r.target)
                expected.append({'id':key,'kind':r.kind,'name':None,'lineage':lineage,'evidence':r.evidence or None})
                expected_links.append({'a':ids[r.source],'r':key,'b':ids[r.target]})
            actual=[{**r,'lineage':json.loads(r['lineage']),'evidence':json.loads(r['evidence']) if r['evidence'] else None} for r in rows]
            if (set(ids.values())!=set(receipt['entityIds']) or receipt['relationCount']!=len(e.relations) or
                sorted(map(_digest,actual))!=sorted(map(_digest,expected)) or sorted(map(_digest,links))!=sorted(map(_digest,expected_links))):
                raise ValueError('COMPILE_GRAPH_INCOMPLETE')
        elif name=='Qdrant':
            points=self.vector.client.retrieve(receipt['collection'],ids=receipt['pointIds'],with_payload=True,with_vectors=False)
            if len(points)!=receipt['pointCount'] or not points:raise ValueError('COMPILE_VECTOR_INCOMPLETE')
            text=data['extraction']['text']
            spans=[(i,text[i:i+self.vector.chunk_size]) for i in range(0,len(text),self.vector.chunk_size) if text[i:i+self.vector.chunk_size].strip()]
            chunks=[value for _,value in spans]
            source=data['identity']['source']
            from .pipeline import stable_id
            expected_ids={stable_id('CSIT',source['source_type'],str(source['source_entity_id']),source['document_id'],source['version'],data['identity']['source_digest'],'chunk',i,data['revision']) for i in range(len(chunks))}
            if set(map(str,receipt['pointIds']))!=expected_ids or {str(p.id) for p in points}!=expected_ids:
                raise ValueError('COMPILE_VECTOR_INCOMPLETE')
            check_intel=stage3a_reconcile_enabled()
            analysis=data['extraction'].get('intelligence') if check_intel else None
            chunk_understanding=None
            if analysis:
                from src.document_intelligence import chunk_understanding as _cu
                chunk_understanding=_cu
            for point in points:
                p=point.payload or {}
                index=p.get('chunk_index')
                if (type(index) is not int or not 0<=index<len(chunks) or p.get('index_state')!='Superseded' or
                    p.get('compilation_revision')!=data['revision'] or p.get('content')!=chunks[index] or
                    p.get('source_type')!=source['source_type'] or p.get('source_entity_id')!=source['source_entity_id'] or
                    p.get('document_id')!=source['document_id'] or p.get('document_version')!=source['version'] or p.get('sha256')!=data['identity']['source_digest']):
                    raise ValueError('COMPILE_VECTOR_SOURCE_MISMATCH')
                if data.get('local_only') is True and (p.get('local_only') is not True or p.get('egress_policy')!='local_only'):
                    raise ValueError('COMPILE_VECTOR_EGRESS_MARKER_MISSING')
                if analysis and chunk_understanding is not None:
                    from src.document_tables import canonicalize_geometry
                    start,chunk_text=spans[index]
                    expected_di=chunk_understanding(analysis,start,start+len(chunk_text),chunk_text)
                    if _digest(canonicalize_geometry(p.get('document_intelligence')))!=_digest(canonicalize_geometry(expected_di)):
                        raise ValueError('COMPILE_VECTOR_INTELLIGENCE_MISMATCH')
                    positions=[r for r in analysis.get('source_locations',[]) if r['start']<start+len(chunk_text) and r['end']>start]
                    pages=sorted({r['page'] for r in positions if type(r.get('page')) is int}|
                                 {r['header_origin']['page'] for r in positions if isinstance(r.get('header_origin'),dict) and type(r['header_origin'].get('page')) is int})
                    if pages and p.get('location')!={'kind':'pdf_page','pages':pages}:
                        raise ValueError('COMPILE_VECTOR_LOCATION_MISMATCH')
        elif name=='Timescale':
            pkg=self._package(data)
            if not pkg:
                if receipt.get('rows')!=0 or data['extraction']['metrics']:raise ValueError('COMPILE_NUMERIC_INCOMPLETE')
                with self.numeric_connect() as c:
                    c.execute('SET TRANSACTION READ ONLY')
                    if c.execute('SELECT count(*) FROM km_test.test_run WHERE test_run_id LIKE %s',('compile:'+data['revision']+':%',)).fetchone()[0]:
                        raise ValueError('COMPILE_NUMERIC_INCOMPLETE')
            else:
                with self.numeric_connect() as c:
                    c.execute('SET TRANSACTION READ ONLY')
                    rid=pkg['test_run']['test_run_id']
                    if receipt['testRunId']!=rid or receipt['rows']!=len(pkg['measurements']):raise ValueError('COMPILE_NUMERIC_INCOMPLETE')
                    run=c.execute('SELECT csit_id,source_record_id,document_id,document_version,content_hash,publish_status FROM km_test.test_run WHERE test_run_id=%s',(rid,)).fetchone()
                    expected=(pkg['test_run']['csit_id'],pkg['test_run']['source_record_id'],pkg['document']['document_id'],pkg['document']['document_version'],pkg['source']['checksum'],'superseded')
                    if not run or tuple(run)!=expected:raise ValueError('COMPILE_NUMERIC_SOURCE_MISMATCH')
                    for table,key in [('test_measurement','measurements'),('test_item_result','results'),('criteria_reference','criteria'),('test_condition','conditions')]:
                        actual=[r[0] for r in c.execute(f'SELECT to_jsonb(t) FROM km_test.{table} t WHERE test_run_id=%s',(rid,)).fetchall()]
                        if len(actual)!=len(pkg[key]):raise ValueError('COMPILE_NUMERIC_INCOMPLETE')
                        # Check every stored source field, including DL/UL,
                        # conditions, limits, original verdict and cell anchors.
                        fields=set(actual[0]) if actual else set()
                        fields-= {'measurement_id','result_id','criteria_id','condition_id','test_run_id'}
                        def projected(row):
                            return {k:row.get('text' if k=='text_value' else k) for k in fields}
                        wanted=[projected(r) for r in pkg[key]]
                        got=[{k:r.get(k) for k in fields} for r in actual]
                        def signature(row):
                            return _digest({k:float(v) if type(v) in (int,float) else v for k,v in row.items()})
                        if sorted(map(signature,got))!=sorted(map(signature,wanted)):raise ValueError('COMPILE_NUMERIC_INCOMPLETE')
        else:raise ValueError('COMPILE_STORE_INVALID')
