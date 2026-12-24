"""Shared Identity sessions with deployment-owned data scope and DEV admission.

Legacy users/bindings/grants are history, never an identity or eligibility source.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
import stat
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


def _policy_file(setting, error):
    """Only administrator-controlled regular files are policy inputs."""
    try:
        path=Path(os.environ[setting])
        if not path.is_absolute(): raise ValueError()
        descriptor=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        with os.fdopen(descriptor,'rb') as stream:
            metadata=os.fstat(stream.fileno())
            owner=int(os.getenv('KM_POLICY_OWNER_UID',str(os.geteuid())))
            if (not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o022
                or owner<0 or metadata.st_uid not in {0,owner}): raise ValueError()
            raw=stream.read(1024*1024+1)
        if len(raw)>1024*1024: raise ValueError()
        value=json.loads(raw)
        if (type(value['schema_version']) is not int or value['schema_version']!=1
            or type(value['policy_version']) is not int or value['policy_version']<1):
            raise ValueError()
        if any(not isinstance(value[k],str) or not value[k].strip()
               for k in ['approved_by','approval_evidence']): raise ValueError()
        expires=datetime.fromisoformat(value['expires_at'].replace('Z','+00:00'))
        if expires<=datetime.now(timezone.utc): raise ValueError()
        return value,hashlib.sha256(raw).hexdigest()
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        raise AccessDenied(error) from None


def instance_policy(principal):
    """A deployment has one data plane; central Active never grants DEV access."""
    value,receipt=_policy_file('KM_DEPLOYMENT_POLICY_FILE','KM_DEPLOYMENT_POLICY_UNAVAILABLE')
    try:
        deployment=os.environ['KM_DEPLOYMENT_ID']
        kind=os.environ['KM_DEPLOYMENT_KIND']
        instance=value['instance_id']
        if (not deployment or kind not in {'dev','production'}
            or value['deployment_id']!=deployment or value['environment']!=kind
            or type(instance) is not str or instance not in VALID_INSTANCE_IDS
            or (kind=='production' and instance=='test')
            or value['issuer']!=principal.issuer
            or value['issuer']!=os.environ['KM_OIDC_ISSUER']
            or ('KM_INSTANCE_ID' in os.environ and os.environ['KM_INSTANCE_ID']!=instance)):
            raise ValueError()
    except (KeyError,TypeError,ValueError):
        raise AccessDenied('KM_DEPLOYMENT_POLICY_MISMATCH') from None
    if kind=='dev':
        admission,admission_receipt=_policy_file('KM_DEVELOPER_ACCESS_POLICY_FILE','KM_DEV_ACCESS_POLICY_REQUIRED')
        try:
            rows=admission['developers']
            if (admission['deployment_id']!=deployment or not isinstance(rows,list)
                or any(set(row)!={'issuer','subject'} or row['issuer']!=value['issuer']
                       or str(uuid.UUID(row['subject']))!=row['subject'] for row in rows)
                or len({row['subject'] for row in rows})!=len(rows)):
                raise ValueError()
        except (KeyError,TypeError,ValueError,AttributeError):
            raise AccessDenied('KM_DEV_ACCESS_POLICY_REQUIRED') from None
        if not any(row['issuer']==principal.issuer and row['subject']==principal.subject for row in rows):
            raise AccessDenied('KM_DEV_ACCESS_DENIED')
        receipt+=':'+admission_receipt
    return (instance,),receipt


def snapshot(issuer, subject, profile, *, complete_missing_km_claims=False):
    principal=Principal.from_verified_claims(issuer,subject,profile)
    from .csit_access import central_client
    client=central_client()
    if complete_missing_km_claims and principal.km_role is None and principal.km_authorization_version is None:
        if os.getenv('KM_DEPLOYMENT_KIND')!='dev':raise AccessDenied('KM_CENTRAL_ACCESS_DENIED')
        # Only a fresh, verified OIDC callback may complete an entirely absent
        # KM claim pair. Keep every signed identity/version field unchanged;
        # verify() still compares them against fresh central authority below.
        value=client.km_access(principal.subject)
        profile={**profile,'km_role':value.get('kmRole'),
                 'km_authorization_version':value.get('kmAuthorizationVersion')}
        principal=Principal.from_verified_claims(issuer,subject,profile)
    if not client.verify(principal): raise AccessDenied('KM_CENTRAL_ACCESS_DENIED')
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
    from .knowledge_access import consume_central_verified
    client=central_client()
    if not consume_central_verified(getattr(client,'base',None),p):
        if not client.verify(p): raise AccessDenied('KM_CENTRAL_ACCESS_DENIED')
    instances,receipt=instance_policy(p)
    if claims.get('policy_receipt')!=receipt: raise AccessDenied('KM_INSTANCE_POLICY_CHANGED')
    if instance is not None and instance not in instances:
        raise AccessDenied('KM_INSTANCE_SCOPE_UNCONFIRMED')
    return p,instances


def projection_marker(claims):
    # Unusable as a password. It also fences profile/policy changes without DDL.
    fields={k:claims[k] for k in ('auth_source','sub','identity_issuer','identity_subject','identity_profile','role','policy_receipt')}
    return '!central-v1!'+hashlib.sha256(json.dumps(fields,sort_keys=True,separators=(',',':')).encode()).hexdigest()
