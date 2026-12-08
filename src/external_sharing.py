"""Owner-approved projections over existing external metadata, never tag grants."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from .knowledge_access import AccessDenied


def source_receipt(doc):
    # Bind exact existing lineage and content, not a hostname or package label.
    url = doc.get('origin_url')
    revision = doc.get('revision_id')
    if not url or not revision or not doc.get('analysis_eligible'):
        raise AccessDenied('KM_EXTERNAL_SHARING_UNCONFIRMED')
    fields = {k:doc.get(k) for k in ('revision_id','source_kind','origin_url','title','summary','_zone_id')}
    return str(revision), hashlib.sha256(json.dumps(fields,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def policy_version(source_id, fingerprint):
    try:
        path = Path(os.environ['KM_EXTERNAL_SHARING_POLICY_FILE'])
        if not path.is_file() or path.stat().st_mode & 0o022: raise ValueError()
        raw=path.read_bytes()
        if len(raw)>1024*1024: raise ValueError()
        data=json.loads(raw)
        if data['schema_version']!=1 or not isinstance(data['sources'],list): raise ValueError()
        rows=[r for r in data['sources'] if r['source_id']==source_id]
        if len(rows)!=1: raise ValueError()
        row=rows[0]
        if (row['status']!='Approved' or row['revoked'] is not False or row['fingerprint']!=fingerprint
            or row['zone'] not in {'wifi','mobile','broadband'}
            or type(row['policy_version']) is not int or row['policy_version']<1
            or not row['approved_by'] or not row['approval_evidence']): raise ValueError()
        expires=datetime.fromisoformat(row['expires_at'].replace('Z','+00:00'))
        if expires<=datetime.now(timezone.utc): raise ValueError()
        # The complete file hash invalidates results on any policy edit. No cache.
        return str(row['policy_version'])+':'+hashlib.sha256(raw).hexdigest(), row['zone']
    except (OSError,KeyError,ValueError,TypeError,AttributeError):
        raise AccessDenied('KM_EXTERNAL_SHARING_UNCONFIRMED') from None


def authorize(doc):
    from .knowledge_access import current_access
    key,fingerprint=source_receipt(doc)
    version,zone=policy_version(key,fingerprint)
    if zone!=doc['_zone_id']: raise AccessDenied('KM_EXTERNAL_SHARING_UNCONFIRMED')
    context=current_access()
    previous=context.external_dependencies.setdefault((key,fingerprint),version)
    if previous!=version: raise AccessDenied('KM_EXTERNAL_SHARING_CHANGED')
    return doc


def revalidate(dependencies):
    for (key,fingerprint),version in tuple(dependencies.items()):
        if policy_version(key,fingerprint)[0]!=version:
            raise AccessDenied('KM_EXTERNAL_SHARING_CHANGED')
