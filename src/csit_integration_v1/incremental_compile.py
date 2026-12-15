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
    finally:temporary.unlink(missing_ok=True)


def prepare_revision(artifact, destination, job, authorize, source_file=None):
    """One explicit source/version per call; fresh ACL before reads and commit.

    No glob, batch scheduler, embedding, model, DB write or active-pointer update.
    A crash can leave only an uncommitted temp file; retry has a stable revision
    identity and validates the complete stored output rather than trusting a name.
    """
    authorize(job)
    path=Path(artifact);raw=path.read_bytes();original_digest=hashlib.sha256(raw).hexdigest()
    original=json.loads(raw)
    extraction=Extraction.model_validate(original['extraction'])
    compiled=(extraction.intelligence or {}).get('compiled') or {}
    ref={'document_id':str(job.get('document_id') or job.get('document_file_id')),
         'version':int(job.get('version') or 1),
         'source_type':job.get('source_type') or ('DocumentLibraryFile' if job.get('document_file_id') else 'TestReport'),
         'source_entity_id':str(job['source_entity_id']) if job.get('source_entity_id') else None}
    source_digest=job.get('expected_sha256') or job.get('content_sha256')
    if not source_digest or compiled.get('source')!=ref or compiled.get('source_digest')!=source_digest:
        raise ValueError('COMPILE_SOURCE_VERSION_MISMATCH')
    if source_file is not None and hashlib.sha256(Path(source_file).read_bytes()).hexdigest()!=source_digest:
        raise ValueError('COMPILE_SOURCE_DIGEST_MISMATCH')
    if source_file is not None and ref['source_type']=='TestReport':
        raise ValueError('COMPILE_REPORT_ADAPTER_REQUIRED')
    identity={'source':ref,'source_digest':source_digest,'artifact_digest':original_digest,'extraction_version':EXTRACTION_VERSION,
              'reparsed':source_file is not None}
    revision=_digest(identity)
    directory=Path(destination);directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    output=directory/(revision+'.json')
    if output.exists():
        stored=json.loads(output.read_bytes())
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
    if source_file is not None:
        from .pipeline import Parser, normalize
        file=Path(source_file)
        base=normalize(Parser().parse(file,file.suffix.lower()),job,())
    updated=enrich_extraction(base,job=job).model_dump(mode='json')
    result={'identity':identity,'revision':revision,'status':'PREPARED','published':False,
            'previous_compiled':compiled,'extraction':updated,'payload_digest':_digest(updated)}
    authorize(job)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=original_digest:raise ValueError('COMPILE_SOURCE_CHANGED')
    if source_file is not None and hashlib.sha256(Path(source_file).read_bytes()).hexdigest()!=source_digest:
        raise ValueError('COMPILE_SOURCE_CHANGED')
    _atomic(output,result)
    return {'revision':revision,'status':'PREPARED','artifact':str(output),'reused':False,'published':False}
