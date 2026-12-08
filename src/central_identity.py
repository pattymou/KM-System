"""Thin Shared Identity session and approved instance-policy adapter.

Legacy users/bindings/grants are history, never an identity or eligibility source.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import uuid

from .knowledge_access import AccessDenied, Principal
from .instance_isolation import VALID_INSTANCE_IDS

AUTH_SOURCE = 'shared-identity-km-v1'
PROFILE_FIELDS = ('account','department','csit_roles','security_version',
                  'authorization_version','data_access_level','km_role','km_authorization_version')


def user_id(principal):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(
        [AUTH_SOURCE, principal.issuer, str(uuid.UUID(principal.subject))], separators=(',',':'))))


def instance_policy(principal):
    """No scope is inferred from central Active, user class or old grants."""
    configured = os.getenv('KM_CENTRAL_INSTANCE_POLICY_FILE','')
    if not configured:
        return (), 'unconfigured'
    try:
        path=Path(configured)
        if not path.is_file() or path.stat().st_mode & 0o022: raise ValueError()
        raw=path.read_bytes()
        if len(raw)>1024*1024: raise ValueError()
        value=json.loads(raw)
        if value['schema_version']!=1 or type(value['policy_version']) is not int or value['policy_version']<1:
            raise ValueError()
        if not value['approved_by'] or not value['approval_evidence']: raise ValueError()
        expires=datetime.fromisoformat(value['expires_at'].replace('Z','+00:00'))
        if expires<=datetime.now(timezone.utc): raise ValueError()
        rows=value['bindings']
        if not isinstance(rows,list): raise ValueError()
        matches=[row for row in rows if row['issuer']==principal.issuer and row['subject']==principal.subject]
        if len(matches)>1: raise ValueError()
        instances=matches[0]['instances'] if matches else []
        if (not isinstance(instances,list) or any(type(x) is not str for x in instances)
            or len(set(instances))!=len(instances) or not set(instances)<=VALID_INSTANCE_IDS): raise ValueError()
        return tuple(sorted(instances)), hashlib.sha256(raw).hexdigest()
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        raise AccessDenied('KM_INSTANCE_POLICY_UNAVAILABLE') from None


def snapshot(issuer, subject, profile):
    principal=Principal.from_verified_claims(issuer,subject,profile)
    from .csit_access import central_client
    if not central_client().verify(principal): raise AccessDenied('KM_CENTRAL_ACCESS_DENIED')
    instances,receipt=instance_policy(principal)
    return dict(auth_source=AUTH_SOURCE,sub=user_id(principal),identity_issuer=issuer,
        identity_subject=subject,identity_profile={key:profile.get(key) for key in PROFILE_FIELDS},
        role=principal.km_role.lower(),policy_receipt=receipt)


def principal_from_session(claims):
    try:
        if claims['auth_source']!=AUTH_SOURCE: raise ValueError()
        issuer=claims['identity_issuer']
        if issuer!=os.environ['KM_OIDC_ISSUER']: raise ValueError()
        p=Principal.from_verified_claims(issuer,claims['identity_subject'],claims['identity_profile'])
        if (p.km_role not in {'User','Admin'} or claims['sub']!=user_id(p)
            or claims['role']!=p.km_role.lower()): raise ValueError()
        return p
    except (KeyError,TypeError,ValueError,AttributeError):
        raise AccessDenied('KM_CENTRAL_SESSION_REQUIRED') from None


def authorize(claims, instance=None):
    p=principal_from_session(claims)
    from .csit_access import central_client
    if not central_client().verify(p): raise AccessDenied('KM_CENTRAL_ACCESS_DENIED')
    instances,receipt=instance_policy(p)
    if claims.get('policy_receipt')!=receipt: raise AccessDenied('KM_INSTANCE_POLICY_CHANGED')
    if instance is not None and instance not in instances:
        raise AccessDenied('KM_INSTANCE_SCOPE_UNCONFIRMED')
    return p,instances


def projection_marker(claims):
    # Unusable as a password. It also fences profile/policy changes without DDL.
    fields={k:claims[k] for k in ('auth_source','sub','identity_issuer','identity_subject','identity_profile','role','policy_receipt')}
    return '!central-v1!'+hashlib.sha256(json.dumps(fields,sort_keys=True,separators=(',',':')).encode()).hexdigest()
