"""CSIT 67ec06e5 authoritative ACL adapter; never authorizes from cached policies."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from functools import lru_cache
from uuid import UUID
import httpx

from .knowledge_access import AccessDenied, Principal, ResourceGrant
from .query_metrics import stage

SOURCE_TYPES = {"TestReport", "DocumentLibraryFile", "VerificationApplicationAttachment", "VendorFile", "EquipmentAttachment"}
HASH_FIELDS = ("schemaVersion", "sourceSystem", "documentId", "version", "sourceType", "sourceEntityId",
               "owningDepartment", "accessScope", "approvedGrants", "permissionVersion", "effectiveStatus",
               "isRevoked", "revokedAt", "isCurrentVersion", "currentVersion", "publicationStatus",
               "approvalMode", "derivedFromLlm", "enforcementRules")
RULES = dict(adminBypassesDepartmentIsolation=False, teamLeaderBypassesDepartmentIsolation=False,
             approvalBypassGrantsCrossDepartmentShare=False, technicalCategoryGrantsShare=False,
             failClosedOnUnknownOrRevoked=True)


def _web_json(value):
    # System.Text.Json's default Web encoder: order matters, Unicode escapes use
    # uppercase hex and HTML-sensitive ASCII is escaped. No sorted-key hashing.
    if isinstance(value, dict):
        return "{" + ",".join(_web_json(k)+":"+_web_json(v) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "["+",".join(_web_json(v) for v in value)+"]"
    raw = json.dumps(value, ensure_ascii=True, separators=(",", ":"))
    if isinstance(value, str):
        raw = raw.replace('\\"', '\\u0022')
        for c in "&'<>+`": raw = raw.replace(c, "\\u%04X" % ord(c))
        raw = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: "\\u"+m[1].upper(), raw)
    return raw


def policy_hash(policy):
    values = {k: policy[k] for k in HASH_FIELDS}
    grants = policy["approvedGrants"]
    values["approvedGrants"] = {k: grants[k] for k in ("sharedTechnicalApproved", "departments", "accounts")}
    values["enforcementRules"] = {k: policy["enforcementRules"][k] for k in RULES}
    # RevokedAt is DateTimeOffset, not a string, in the C# hash input.
    encoded = _web_json(values)
    if policy["revokedAt"] is not None:
        encoded = encoded.replace('"revokedAt":'+_web_json(policy["revokedAt"]),
                                  '"revokedAt":'+json.dumps(policy["revokedAt"]))
    return hashlib.sha256(encoded.encode()).hexdigest()


@dataclass(frozen=True)
class ResourceRef:
    document_id: str
    version: int
    source_type: str
    source_entity_id: str | None = None

    def __post_init__(self):
        try:
            if str(UUID(self.document_id)) != self.document_id.lower() or type(self.version) is not int or self.version < 1 or self.source_type not in SOURCE_TYPES:
                raise ValueError()
            if self.source_entity_id is not None: UUID(self.source_entity_id)
        except (TypeError, ValueError, AttributeError):
            raise AccessDenied("KM_SOURCE_REFERENCE_INVALID") from None


def validate_policy(value, ref: ResourceRef | None = None):
    try:
        if not isinstance(value, dict) or value["schemaVersion"] != "1.0" or value["sourceSystem"] != "CSIT": raise ValueError()
        actual = ResourceRef(value["documentId"], value["version"], value["sourceType"], value["sourceEntityId"])
        if ref and (actual.document_id != ref.document_id or actual.version != ref.version or actual.source_type != ref.source_type
                    or (ref.source_entity_id and actual.source_entity_id != ref.source_entity_id)): raise ValueError()
        if type(value["permissionVersion"]) is not int or value["permissionVersion"] < 1: raise ValueError()
        if type(value["currentVersion"]) is not int or value["currentVersion"] < 1: raise ValueError()
        if value["enforcementRules"] != RULES or any(type(v) is not bool for v in value["enforcementRules"].values()): raise ValueError()
        if any(type(value[k]) is not bool for k in ("isRevoked", "isCurrentVersion", "derivedFromLlm")): raise ValueError()
        grants = value["approvedGrants"]
        if type(grants["sharedTechnicalApproved"]) is not bool: raise ValueError()
        if any(not isinstance(grants[k], list) or len(grants[k]) > 20 or
               any(not isinstance(v, str) or not v.strip() or len(v) > 100 for v in grants[k]) for k in ("departments", "accounts")): raise ValueError()
        if value["revokedAt"] is not None: datetime.fromisoformat(value["revokedAt"].replace("Z", "+00:00"))
        if not re.fullmatch(r"[0-9a-f]{64}", value["policyHash"]) or policy_hash(value) != value["policyHash"]: raise ValueError()
        return value
    except (ValueError, KeyError, TypeError, AttributeError):
        raise AccessDenied("KM_SOURCE_POLICY_INVALID") from None


class PolicyFence:
    """Persistent replay fence only. Stored policy is NEVER used to grant reads."""
    def __init__(self, connect): self.connect = connect

    def observe(self, policy):
        try:
            with self.connect() as connection:
                row = connection.execute("""INSERT INTO km_csit_access_policy_fences
                    (document_id,document_version,source_type,permission_version,policy_hash)
                    VALUES(%s,%s,%s,%s,%s) ON CONFLICT(document_id,document_version,source_type)
                    DO UPDATE SET permission_version=EXCLUDED.permission_version,policy_hash=EXCLUDED.policy_hash
                    WHERE km_csit_access_policy_fences.permission_version < EXCLUDED.permission_version
                       OR (km_csit_access_policy_fences.permission_version=EXCLUDED.permission_version
                           AND km_csit_access_policy_fences.policy_hash=EXCLUDED.policy_hash)
                    RETURNING permission_version""", (policy["documentId"], policy["version"], policy["sourceType"],
                                                       policy["permissionVersion"], policy["policyHash"])).fetchone()
                if row is None: raise AccessDenied("KM_SOURCE_POLICY_STALE")
        except AccessDenied: raise
        except Exception: raise AccessDenied("KM_SOURCE_POLICY_FENCE_UNAVAILABLE") from None


class AuthorityClient:
    def __init__(self, base_url, auth, fence, transport=None, publication=None):
        from urllib.parse import urlsplit
        parsed=urlsplit(base_url)
        if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('','/'):
            raise AccessDenied("KM_SOURCE_HTTPS_REQUIRED")
        self.base, self.auth, self.fence = base_url.rstrip("/"), auth, fence
        self.publication = publication
        self.http = httpx.Client(verify=True, follow_redirects=False, timeout=8, transport=transport)

    def get(self, path, params=None, *, policy_lookup=False, equipment_lookup=False):
        kind='central_km_access' if path.endswith('/km-access-status') else 'csit_identity' if path.endswith('/access-status') else 'csit_source_policy' if policy_lookup else 'csit_equipment_api' if equipment_lookup else 'csit_api'
        with stage(kind):return self._get(path,params,policy_lookup=policy_lookup,equipment_lookup=equipment_lookup)

    def _get(self, path, params=None, *, policy_lookup=False, equipment_lookup=False):
        try:
            with stage('m2m_headers'):
                headers = {**self.auth.headers(("csit.document.read",)), "Cache-Control": "no-store", "Pragma": "no-cache"}
            response = self.http.get(self.base+"/api/integrations/km/v2/"+path, params=params, headers=headers)
            directives = {v.strip().lower() for v in response.headers.get("cache-control", "").split(",")}
            if "no-store" not in directives or int(response.headers.get("age", "0")) > 0: raise ValueError()
            if len(response.content) > 128*1024: raise ValueError()
            # A TLS-verified, authenticated policy endpoint's uncached RFC
            # ProblemDetails 404 denies this exact source. It is not an outage
            # and must not prevent other independently authorized sources.
            if policy_lookup and response.status_code == 404 and response.headers.get("content-type", "").split(';')[0].strip() == 'application/problem+json':
                problem = response.json()
                if (isinstance(problem, dict) and type(problem.get('status')) is int and problem['status'] == 404
                        and problem.get('title') == 'Not Found'
                        and problem.get('type') == 'https://tools.ietf.org/html/rfc9110#section-15.5.5'):
                    raise AccessDenied('KM_SOURCE_ACCESS_DENIED')
            if equipment_lookup and response.status_code == 403: raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED')
            if equipment_lookup and path.endswith('/live-status') and response.status_code == 404:
                body = response.json()
                if isinstance(body, dict) and set(body) == {'error'} and body.get('error') == 'equipment_not_found':
                    raise AccessDenied('KM_EQUIPMENT_NOT_FOUND')
            if response.status_code != 200: raise ValueError()
            return response.json()
        except AccessDenied:
            raise
        except Exception:
            raise AccessDenied("KM_SOURCE_AUTHORITY_UNAVAILABLE") from None

    def policy(self, ref):
        value = validate_policy(self.get(f"documents/{ref.document_id}/access-policy", {"version":ref.version,"sourceType":ref.source_type}, policy_lookup=True), ref)
        self.fence.observe(value)
        return value

    def identity(self, subject):
        try:
            UUID(subject)
            value = self.get(f"identities/{subject}/access-status")
            if (value["schemaVersion"] != "1.0" or value["sourceSystem"] != "CSIT" or value["subject"] != subject
                or value["isActive"] is not True or not value["department"] or not value["account"]
                or value["accessScope"] not in {"CsitStaff", "RdApplicant"}
                or value["isCsitInternal"] is not (value["accessScope"] == "CsitStaff")
                or value["enforcementRules"] != dict(adminBypassesDepartmentIsolation=False, teamLeaderBypassesDepartmentIsolation=False,rejectOnVersionMismatch=True)
                or any(type(value[k]) is not bool for k in ("isCsitInternal","isAdmin","isTeamLeader"))
                or any(type(value[k]) is not int for k in ("securityVersion", "authorizationVersion"))): raise ValueError()
            checked = datetime.fromisoformat(value["checkedAtUtc"].replace("Z", "+00:00"))
            if not -5 <= (datetime.now(timezone.utc)-checked).total_seconds() <= 60: raise ValueError()
            return value
        except AccessDenied: raise
        except Exception: raise AccessDenied("KM_SUBJECT_AUTHORITY_UNAVAILABLE") from None

    def km_access(self, subject):
        try:
            UUID(subject)
            value = self.get(f"identities/{subject}/km-access-status")
            if (value['subject'] != subject or value['kmAccessStatus'] not in {'Active','Disabled','Pending','NotConfigured'}
                or type(value['isActive']) is not bool or type(value['csitAccessActive']) is not bool
                or value['identityCategory'] not in {'CsitStaff','RdApplicant'}
                or not isinstance(value['account'],str) or not value['account'].strip()
                or not isinstance(value['department'],str) or not value['department'].strip()
                or type(value['securityVersion']) is not int or value['securityVersion'] < 1): raise ValueError()
            for field in ('kmAuthorizationVersion','csitAuthorizationVersion'):
                if value[field] is not None and (type(value[field]) is not int or value[field]<1): raise ValueError()
            checked = datetime.fromisoformat(value['checkedAtUtc'].replace('Z','+00:00'))
            if not -5 <= (datetime.now(timezone.utc)-checked).total_seconds() <= 60: raise ValueError()
            return value
        except AccessDenied: raise
        except Exception: raise AccessDenied('KM_SUBJECT_AUTHORITY_UNAVAILABLE') from None

    def verify(self, principal):
        value = self.km_access(principal.subject)
        common = (value['account'].strip().casefold() == principal.account.casefold()
            and value['department'].strip().casefold() == principal.department.casefold()
            and value['securityVersion'] == principal.security_version
            and value['identityCategory'] in principal.roles)
        if not common: return False
        status = value['kmAccessStatus']
        # Only explicit central Active authorizes KM; no CSIT eligibility fallback.
        return (status == 'Active' and value['isActive'] is True and value['kmRole'] in {'User','Admin'}
            and value['kmRole'] == principal.km_role
            and value['kmAuthorizationVersion'] is not None
            and value['kmAuthorizationVersion'] == principal.km_authorization_version
            and principal.authorization_version == (value['csitAuthorizationVersion']
                if value['csitAccessActive'] else value['kmAuthorizationVersion']))

    def equipment_search(self, principal, query, page=1, page_size=20):
        if (not isinstance(query,str) or not 2<=len(query.strip())<=100
            or type(page) is not int or not 1<=page<=100
            or type(page_size) is not int or not 1<=page_size<=50):
            raise AccessDenied('KM_EQUIPMENT_QUERY_REQUIRED')
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        value=self.get('equipment/search',{'subject':principal.subject,'q':query.strip(),
                                         'page':page,'pageSize':page_size},equipment_lookup=True)
        try:
            if (not isinstance(value,dict) or set(value)!={'items','page','pageSize','hasMore'}
                or type(value['page']) is not int or value['page']!=page
                or type(value['pageSize']) is not int or value['pageSize']!=page_size
                or type(value['hasMore']) is not bool or not isinstance(value['items'],list)
                or len(value['items'])>page_size): raise ValueError()
            identifiers=set()
            for item in value['items']:
                if (not isinstance(item,dict) or set(item)!={'equipmentId','equipmentName','model','checkedAtUtc'}
                    or not isinstance(item['equipmentId'],str)
                    or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',item['equipmentId'])
                    or item['equipmentId'] in identifiers
                    or not isinstance(item['equipmentName'],str) or not item['equipmentName'].strip()
                    or (item['model'] is not None and not isinstance(item['model'],str))): raise ValueError()
                checked=datetime.fromisoformat(item['checkedAtUtc'].replace('Z','+00:00'))
                if not -5 <= (datetime.now(timezone.utc)-checked).total_seconds() <= 60: raise ValueError()
                identifiers.add(item['equipmentId'])
        except (KeyError,ValueError,TypeError,AttributeError):
            raise AccessDenied('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE') from None
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        return value

    def equipment_status(self, principal, equipment_id):
        from urllib.parse import quote
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        # Exact ID only. No full-asset DTO or client-supplied subject fallback.
        if not isinstance(equipment_id,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',equipment_id):
            raise AccessDenied('KM_EQUIPMENT_ID_REQUIRED')
        value = self.get('equipment/'+quote(equipment_id,safe='')+'/live-status', {'subject':principal.subject},equipment_lookup=True)
        fields={'equipmentId','equipmentName','model','isInUse','custodian','checkedAtUtc'}
        internal = principal.roles & {'CsitStaff','RdApplicant'} == {'CsitStaff'}
        external = principal.roles & {'CsitStaff','RdApplicant'} == {'RdApplicant'}
        if not (internal or external): raise AccessDenied('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE')
        if internal: fields = fields | {'borrowedUntilUtc'}
        try:
            if (not isinstance(value,dict) or set(value)!=fields or value['equipmentId']!=equipment_id
                or type(value['isInUse']) is not bool
                or any(not isinstance(value[k],str) or not value[k].strip() for k in ('equipmentName','custodian'))
                or (value['model'] is not None and not isinstance(value['model'],str))): raise ValueError()
            checked=datetime.fromisoformat(value['checkedAtUtc'].replace('Z','+00:00'))
            if checked.utcoffset() != timedelta(0): raise ValueError()
            if internal and value['borrowedUntilUtc'] is not None:
                end=datetime.fromisoformat(value['borrowedUntilUtc'].replace('Z','+00:00'))
                if end.utcoffset() != timedelta(0) or not value['isInUse']: raise ValueError()
            if not -5 <= (datetime.now(timezone.utc)-checked).total_seconds() <= 60: raise ValueError()
        except (KeyError,ValueError,TypeError,AttributeError):
            raise AccessDenied('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE') from None
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        return value

    def grant(self, principal, ref, source_key, revision):
        policy = self.policy(ref)
        generation = self.publication.current(ref) if self.publication and ref.source_type == 'TestReport' else 'legacy'
        compilation=self.publication.compilation(ref) if self.publication else None
        if compilation:generation+=':compile:'+compilation
        grants = policy["approvedGrants"]
        scope = {"SharedTechnical":"shared", "DepartmentExclusive":"department", "CsitInternal":"csit_internal"}.get(policy["accessScope"], "unknown")
        explicit = (principal.account.casefold() in {v.strip().casefold() for v in grants["accounts"]}
                    or principal.department.casefold() in {v.strip().casefold() for v in grants["departments"]})
        valid = (policy["effectiveStatus"] == "Active" and policy["publicationStatus"] == "Published"
                 and not policy["isRevoked"] and not policy["derivedFromLlm"] and policy["currentVersion"]==ref.version)
        if scope == "shared": valid = valid and grants["sharedTechnicalApproved"] and ref.source_type not in {"TestReport","VerificationApplicationAttachment"}
        if ref.source_type == "TestReport" and scope != "department": valid = False
        return ResourceGrant(source_key, revision, scope, policy["owningDepartment"] or "", bool(valid), bool(valid),
                             policy["isCurrentVersion"], f"{policy['permissionVersion']}:{policy['policyHash']}:{generation}",
                             ref.source_type == "TestReport", explicit, compilation)

    def close(self):
        self.http.close()
        self.auth.close()


@lru_cache(maxsize=1)
def authority_client():
    import os, psycopg
    if os.environ.get("KM_ENV") == "dev_isolated":
        from km_dev_integration.config import Settings
        from km_dev_integration.auth import ClientCredentialsProvider
    else:
        from .csit_integration_v1.config import Settings
        from .csit_integration_v1.auth import ClientCredentialsProvider
    settings = Settings.from_env()
    if not settings.db_url:
        raise AccessDenied("KM_SOURCE_POLICY_FENCE_UNAVAILABLE")
    from .csit_integration_v1.report_publication import ReportPublication
    connect = lambda: psycopg.connect(settings.db_url)
    return AuthorityClient(settings.csit_base_url, ClientCredentialsProvider(settings), PolicyFence(connect), publication=ReportPublication(connect))


@lru_cache(maxsize=1)
def central_client():
    """Control uses the same approved M2M client without a source-policy DB."""
    from .csit_integration_v1.config import Settings
    from .csit_integration_v1.auth import ClientCredentialsProvider
    settings=Settings.from_env()
    return AuthorityClient(settings.csit_base_url, ClientCredentialsProvider(settings), None)
