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

    def get(self, path, params=None, *, policy_lookup=False, equipment_lookup=False, stage4_lookup=None):
        kind=('central_km_access' if path.endswith('/km-access-status')
              else 'csit_identity' if path.endswith('/access-status')
              else 'csit_source_policy' if policy_lookup
              else 'csit_stage4_api' if stage4_lookup
              else 'csit_equipment_api' if equipment_lookup
              else 'csit_api')
        with stage(kind):return self._get(path,params,policy_lookup=policy_lookup,equipment_lookup=equipment_lookup,stage4_lookup=stage4_lookup)

    def _get(self, path, params=None, *, policy_lookup=False, equipment_lookup=False, stage4_lookup=None):
        try:
            with stage('m2m_headers'):
                headers = {**self.auth.headers(("csit.document.read",)), "Cache-Control": "no-store", "Pragma": "no-cache"}
            response = self.http.get(self.base+"/api/integrations/km/v2/"+path, params=params, headers=headers)
            directives = {v.strip().lower() for v in response.headers.get("cache-control", "").split(",")}
            if "no-store" not in directives or int(response.headers.get("age", "0")) > 0: raise ValueError()
            max_bytes = 512*1024 if stage4_lookup else 128*1024
            if len(response.content) > max_bytes: raise ValueError()
            # A TLS-verified, authenticated policy endpoint's uncached RFC
            # ProblemDetails 404 denies this exact source. It is not an outage
            # and must not prevent other independently authorized sources.
            if policy_lookup and response.status_code == 404 and response.headers.get("content-type", "").split(';')[0].strip() == 'application/problem+json':
                problem = response.json()
                if (isinstance(problem, dict) and type(problem.get('status')) is int and problem['status'] == 404
                        and problem.get('title') == 'Not Found'
                        and problem.get('type') == 'https://tools.ietf.org/html/rfc9110#section-15.5.5'):
                    raise AccessDenied('KM_SOURCE_ACCESS_DENIED')
            if stage4_lookup:
                if response.status_code == 400:
                    raise AccessDenied('KM_LIVE_QUERY_INVALID')
                if response.status_code == 403:
                    raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED' if stage4_lookup == 'reservation' else 'KM_CASE_ACCESS_DENIED')
                if response.status_code == 404:
                    body = response.json()
                    if isinstance(body, dict) and set(body) == {'error'}:
                        err = body.get('error')
                        if stage4_lookup == 'reservation' and err == 'equipment_not_found' and path.endswith('/reservation-availability'):
                            raise AccessDenied('KM_EQUIPMENT_NOT_FOUND')
                        if stage4_lookup == 'reservation' and err == 'environment_not_found' and path.endswith('/reservation-availability'):
                            raise AccessDenied('KM_ENVIRONMENT_NOT_FOUND')
                        if stage4_lookup == 'case' and err == 'application_not_found' and path.endswith('/progress'):
                            raise AccessDenied('KM_APPLICATION_NOT_FOUND')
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

    # ---- Stage 4B: Equipment & Environment Reservation Availability (CSIT 4bc78066 contract) ----

    @staticmethod
    def _parse_utc_ts(value, *, fresh=False):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('timestamp required')
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
            raise ValueError('UTC offset required')
        if fresh and not -5 <= (datetime.now(timezone.utc) - dt).total_seconds() <= 60:
            raise ValueError('stale checkedAtUtc')
        return dt

    @staticmethod
    def _parse_date_only(value):
        if value is None:
            return None
        if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            raise ValueError('invalid DateOnly')
        datetime.strptime(value, '%Y-%m-%d')
        return value

    @classmethod
    def _validate_window_args(cls, from_utc, to_utc):
        try:
            start = datetime.fromisoformat(from_utc.replace('Z', '+00:00')) if isinstance(from_utc, str) else None
            end = datetime.fromisoformat(to_utc.replace('Z', '+00:00')) if isinstance(to_utc, str) else None
            if start is None or end is None or start.tzinfo is None or end.tzinfo is None:
                raise ValueError()
            start_u = start.astimezone(timezone.utc)
            end_u = end.astimezone(timezone.utc)
            if end_u <= start_u or (end_u - start_u) > timedelta(days=31):
                raise ValueError()
            return start_u.isoformat().replace('+00:00', 'Z'), end_u.isoformat().replace('+00:00', 'Z')
        except Exception:
            raise AccessDenied('KM_LIVE_QUERY_INVALID') from None

    @classmethod
    def _validate_borrower(cls, borrower):
        if borrower is None:
            return
        if not isinstance(borrower, dict) or set(borrower) != {
            'borrowerName', 'borrowerDepartment', 'reservationNo',
            'borrowedAtUtc', 'plannedEndUtc', 'isOverdue',
        }:
            raise ValueError('invalid currentBorrower')
        for k in ('borrowerName', 'borrowerDepartment', 'reservationNo'):
            if not isinstance(borrower[k], str):
                raise ValueError('invalid borrower str')
        if type(borrower['isOverdue']) is not bool:
            raise ValueError('invalid borrower bool')
        if borrower['borrowedAtUtc'] is not None:
            cls._parse_utc_ts(borrower['borrowedAtUtc'])
        if borrower['plannedEndUtc'] is not None:
            cls._parse_utc_ts(borrower['plannedEndUtc'])

    @classmethod
    def _validate_blocking_and_slots(cls, value):
        blocks = value['blockingReservations']
        slots = value['availableSlots']
        if (not isinstance(blocks, list) or len(blocks) > 100
                or type(value['totalBlockingReservationCount']) is not int
                or value['totalBlockingReservationCount'] < len(blocks)
                or type(value['blockingReservationsTruncated']) is not bool
                or value['blockingReservationsTruncated'] != (value['totalBlockingReservationCount'] > len(blocks))):
            raise ValueError('invalid blockingReservations envelope')
        for b in blocks:
            if not isinstance(b, dict) or set(b) != {
                'reservationNo', 'reservationStatus', 'reservationMode',
                'startUtc', 'endUtc', 'isOverdue', 'conflictingEquipment',
            }:
                raise ValueError('invalid blocking reservation')
            if (not isinstance(b['reservationNo'], str) or not b['reservationNo'].strip()
                    or b['reservationStatus'] not in {'Pending', 'Approved', 'Borrowed'}
                    or b['reservationMode'] not in {'Direct', 'Environment'}
                    or type(b['isOverdue']) is not bool
                    or not isinstance(b['conflictingEquipment'], list)):
                raise ValueError('invalid blocking reservation fields')
            st = cls._parse_utc_ts(b['startUtc'])
            en = cls._parse_utc_ts(b['endUtc'])
            if en <= st:
                raise ValueError('invalid blocking range')
            for ce in b['conflictingEquipment']:
                if (not isinstance(ce, dict) or set(ce) != {'equipmentId', 'equipmentName', 'model'}
                        or not isinstance(ce['equipmentId'], str) or not ce['equipmentId'].strip()
                        or not isinstance(ce['equipmentName'], str)
                        or (ce['model'] is not None and not isinstance(ce['model'], str))):
                    raise ValueError('invalid conflictingEquipment')
        if (not isinstance(slots, list) or len(slots) > 100
                or type(value['totalAvailableSlotCount']) is not int
                or value['totalAvailableSlotCount'] < len(slots)
                or type(value['availableSlotsTruncated']) is not bool
                or value['availableSlotsTruncated'] != (value['totalAvailableSlotCount'] > len(slots))):
            raise ValueError('invalid availableSlots envelope')
        for s in slots:
            if not isinstance(s, dict) or set(s) != {'startUtc', 'endUtc', 'durationMinutes'}:
                raise ValueError('invalid slot')
            st = cls._parse_utc_ts(s['startUtc'])
            en = cls._parse_utc_ts(s['endUtc'])
            dur = s['durationMinutes']
            if en <= st or type(dur) not in (int, float) or dur <= 0:
                raise ValueError('invalid slot values')
        if not isinstance(value['blockingReasons'], list) or any(not isinstance(r, str) for r in value['blockingReasons']):
            raise ValueError('invalid blockingReasons')
        conf = value['confirmationStatus']
        avail = value['availabilityStatus']
        resv = value['isReservable']
        full = value['isWindowFullyAvailable']
        if conf not in {'Confirmed', 'UnableToConfirm'}:
            raise ValueError('invalid confirmationStatus')
        if conf == 'UnableToConfirm' or avail == 'UnableToConfirm':
            if resv is not None or full is not None or slots:
                raise ValueError('UnableToConfirm invariant violated')
        else:
            if type(resv) is not bool or type(full) is not bool:
                raise ValueError('Confirmed bool required')
            if not resv and slots:
                raise ValueError('non-reservable cannot have slots')
            if avail == 'Available' and not (resv and full):
                raise ValueError('Available invariant violated')
            if avail == 'PartiallyAvailable' and not (resv and not full and len(slots) > 0):
                raise ValueError('PartiallyAvailable invariant violated')
            if avail in {'FullyBooked', 'NotBookable', 'FixedInEnvironment', 'NotReady'} and (resv or full or slots):
                raise ValueError('blocked status invariant violated')

    def equipment_reservation_availability(self, principal, equipment_id, from_utc, to_utc):
        from urllib.parse import quote
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        if principal.roles & {'CsitStaff', 'RdApplicant'} != {'CsitStaff'}:
            raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED')
        if not isinstance(equipment_id, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', equipment_id):
            raise AccessDenied('KM_EQUIPMENT_ID_REQUIRED')
        from_s, to_s = self._validate_window_args(from_utc, to_utc)
        value = self.get(
            'equipment/' + quote(equipment_id, safe='') + '/reservation-availability',
            {'subject': principal.subject, 'fromUtc': from_s, 'toUtc': to_s},
            stage4_lookup='reservation',
        )
        expected_keys = {
            'equipmentId', 'equipmentName', 'model', 'equipmentCount',
            'authoritativeStatus', 'isMasterStatusBookable',
            'isFixedInEnvironment', 'fixedEnvironmentId', 'fixedEnvironmentName',
            'custodian', 'isInUse', 'usageStatus', 'currentBorrower', 'hasOverdueUnreturned',
            'fromUtc', 'toUtc', 'availabilityStatus', 'confirmationStatus',
            'isReservable', 'isWindowFullyAvailable', 'blockingReasons',
            'blockingReservations', 'totalBlockingReservationCount', 'blockingReservationsTruncated',
            'availableSlots', 'totalAvailableSlotCount', 'availableSlotsTruncated', 'checkedAtUtc',
        }
        try:
            if (not isinstance(value, dict) or set(value) != expected_keys
                    or value['equipmentId'] != equipment_id
                    or not isinstance(value['equipmentName'], str) or not value['equipmentName'].strip()
                    or (value['model'] is not None and not isinstance(value['model'], str))
                    or type(value['equipmentCount']) is not int or value['equipmentCount'] < 1
                    or not isinstance(value['authoritativeStatus'], str) or not value['authoritativeStatus'].strip()
                    or type(value['isMasterStatusBookable']) is not bool
                    or type(value['isFixedInEnvironment']) is not bool
                    or not isinstance(value['custodian'], str) or not value['custodian'].strip()
                    or type(value['isInUse']) is not bool
                    or value['usageStatus'] not in {'Idle', 'InUse'}
                    or type(value['hasOverdueUnreturned']) is not bool
                    or value['availabilityStatus'] not in {'Available', 'PartiallyAvailable', 'FullyBooked', 'NotBookable', 'FixedInEnvironment', 'UnableToConfirm'}):
                raise ValueError('invalid equipment reservation dto')
            if value['fixedEnvironmentId'] is not None:
                UUID(str(value['fixedEnvironmentId']))
            if value['fixedEnvironmentName'] is not None and not isinstance(value['fixedEnvironmentName'], str):
                raise ValueError('invalid fixedEnvironmentName')
            self._validate_borrower(value['currentBorrower'])
            fr = self._parse_utc_ts(value['fromUtc'])
            to = self._parse_utc_ts(value['toUtc'])
            if to <= fr: raise ValueError('invalid window')
            self._parse_utc_ts(value['checkedAtUtc'], fresh=True)
            self._validate_blocking_and_slots(value)
        except (KeyError, ValueError, TypeError, AttributeError):
            raise AccessDenied('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE') from None
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        return value

    def environment_search(self, principal, query=None, page=1, page_size=20):
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        if principal.roles & {'CsitStaff', 'RdApplicant'} != {'CsitStaff'}:
            raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED')
        q = query.strip() if isinstance(query, str) else None
        if (query is not None and not isinstance(query, str)) or (q is not None and len(q) > 100):
            raise AccessDenied('KM_LIVE_QUERY_INVALID')
        if type(page) is not int or not 1 <= page <= 100 or type(page_size) is not int or not 1 <= page_size <= 50:
            raise AccessDenied('KM_LIVE_QUERY_INVALID')
        params = {'subject': principal.subject, 'page': page, 'pageSize': page_size}
        if q: params['q'] = q
        value = self.get('environments/search', params, stage4_lookup='reservation')
        try:
            if (not isinstance(value, dict) or set(value) != {'items', 'page', 'pageSize', 'hasMore', 'checkedAtUtc'}
                    or type(value['page']) is not int or value['page'] != page
                    or type(value['pageSize']) is not int or value['pageSize'] != page_size
                    or type(value['hasMore']) is not bool or not isinstance(value['items'], list)
                    or len(value['items']) > page_size):
                raise ValueError('invalid env search envelope')
            self._parse_utc_ts(value['checkedAtUtc'], fresh=True)
            seen = set()
            item_keys = {'environmentId', 'environmentCode', 'environmentName', 'site',
                         'environmentStatus', 'readinessStatus', 'equipmentCount', 'presentEquipmentCount', 'checkedAtUtc'}
            for it in value['items']:
                if not isinstance(it, dict) or set(it) != item_keys:
                    raise ValueError('invalid env search item')
                UUID(str(it['environmentId']))
                if it['environmentId'] in seen: raise ValueError('duplicate env')
                seen.add(it['environmentId'])
                for k in ('environmentCode', 'environmentName', 'site', 'environmentStatus', 'readinessStatus'):
                    if not isinstance(it[k], str): raise ValueError('invalid env field')
                if (type(it['equipmentCount']) is not int or it['equipmentCount'] < 0
                        or type(it['presentEquipmentCount']) is not int or it['presentEquipmentCount'] < 0):
                    raise ValueError('invalid env count')
                self._parse_utc_ts(it['checkedAtUtc'], fresh=True)
        except (KeyError, ValueError, TypeError, AttributeError):
            raise AccessDenied('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE') from None
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        return value

    def environment_reservation_availability(self, principal, environment_id, from_utc, to_utc):
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        if principal.roles & {'CsitStaff', 'RdApplicant'} != {'CsitStaff'}:
            raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED')
        try:
            env_guid = str(UUID(str(environment_id)))
        except Exception:
            raise AccessDenied('KM_LIVE_QUERY_INVALID') from None
        from_s, to_s = self._validate_window_args(from_utc, to_utc)
        value = self.get(
            f'environments/{env_guid}/reservation-availability',
            {'subject': principal.subject, 'fromUtc': from_s, 'toUtc': to_s},
            stage4_lookup='reservation',
        )
        expected_keys = {
            'environmentId', 'environmentCode', 'environmentName', 'site',
            'environmentStatus', 'readinessStatus',
            'equipmentCount', 'presentEquipmentCount', 'inUseEquipmentCount', 'hasOverdueUnreturned',
            'fromUtc', 'toUtc', 'availabilityStatus', 'confirmationStatus',
            'isReservable', 'isWindowFullyAvailable', 'blockingReasons', 'readinessIssues',
            'blockingReservations', 'totalBlockingReservationCount', 'blockingReservationsTruncated',
            'availableSlots', 'totalAvailableSlotCount', 'availableSlotsTruncated',
            'memberEquipment', 'totalMemberEquipmentCount', 'memberEquipmentTruncated', 'checkedAtUtc',
        }
        try:
            if (not isinstance(value, dict) or set(value) != expected_keys
                    or str(UUID(str(value['environmentId']))) != env_guid
                    or any(not isinstance(value[k], str) for k in ('environmentCode', 'environmentName', 'site', 'environmentStatus', 'readinessStatus'))
                    or any(type(value[k]) is not int or value[k] < 0 for k in ('equipmentCount', 'presentEquipmentCount', 'inUseEquipmentCount'))
                    or type(value['hasOverdueUnreturned']) is not bool
                    or value['availabilityStatus'] not in {'Available', 'PartiallyAvailable', 'FullyBooked', 'NotReady', 'UnableToConfirm'}
                    or not isinstance(value['readinessIssues'], list)):
                raise ValueError('invalid env availability dto')
            for issue in value['readinessIssues']:
                if (not isinstance(issue, dict) or set(issue) != {'issueType', 'equipmentId', 'equipmentName', 'authoritativeStatus', 'message'}
                        or not isinstance(issue['issueType'], str) or not isinstance(issue['message'], str)):
                    raise ValueError('invalid readinessIssue')
            members = value['memberEquipment']
            if (not isinstance(members, list) or len(members) > 100
                    or type(value['totalMemberEquipmentCount']) is not int
                    or value['totalMemberEquipmentCount'] < len(members)
                    or type(value['memberEquipmentTruncated']) is not bool
                    or value['memberEquipmentTruncated'] != (value['totalMemberEquipmentCount'] > len(members))):
                raise ValueError('invalid memberEquipment envelope')
            member_keys = {'equipmentId', 'equipmentName', 'model', 'authoritativeStatus', 'isMasterStatusBookable',
                           'isInEnvironment', 'custodian', 'isInUse', 'usageStatus', 'currentBorrower', 'hasOverdueUnreturned'}
            for m in members:
                if (not isinstance(m, dict) or set(m) != member_keys
                        or not isinstance(m['equipmentId'], str) or not isinstance(m['equipmentName'], str)
                        or (m['model'] is not None and not isinstance(m['model'], str))
                        or not isinstance(m['authoritativeStatus'], str)
                        or type(m['isMasterStatusBookable']) is not bool
                        or type(m['isInEnvironment']) is not bool
                        or (m['custodian'] is not None and not isinstance(m['custodian'], str))
                        or type(m['isInUse']) is not bool or m['usageStatus'] not in {'Idle', 'InUse'}
                        or type(m['hasOverdueUnreturned']) is not bool):
                    raise ValueError('invalid memberEquipment item')
                self._validate_borrower(m['currentBorrower'])
            fr = self._parse_utc_ts(value['fromUtc'])
            to = self._parse_utc_ts(value['toUtc'])
            if to <= fr: raise ValueError('invalid window')
            self._parse_utc_ts(value['checkedAtUtc'], fresh=True)
            self._validate_blocking_and_slots(value)
        except (KeyError, ValueError, TypeError, AttributeError):
            raise AccessDenied('KM_EQUIPMENT_AUTHORITY_UNAVAILABLE') from None
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        return value

    # ---- Stage 4C: Verification Application & Case Progress (CSIT 4bc78066 contract) ----

    @classmethod
    def _validate_case_progress_fields(cls, value):
        if (not isinstance(value['applicationNo'], str) or not value['applicationNo'].strip()
                or (value['productModel'] is not None and not isinstance(value['productModel'], str))
                or not isinstance(value['projectName'], str)
                or not isinstance(value['department'], str)
                or value['applicationStatus'] not in {'Draft', 'Submitted', 'Returned', 'Accepted', 'Rejected'}
                or type(value['hasExecutionCase']) is not bool):
            raise ValueError('invalid application core fields')
        for ts_k in ('submittedAtUtc', 'acceptedAtUtc', 'returnedAtUtc', 'rejectedAtUtc'):
            if value[ts_k] is not None:
                cls._parse_utc_ts(value[ts_k])
        cls._parse_utc_ts(value['updatedAtUtc'])
        cls._parse_utc_ts(value['checkedAtUtc'], fresh=True)
        cls._parse_date_only(value['expectedEndDate'])
        if not value['hasExecutionCase']:
            if any(value[k] is not None for k in ('caseStatus', 'totalTasks', 'completedTasks', 'progressPercent')):
                raise ValueError('unprovisioned case must have null execution metrics')
        else:
            if (value['caseStatus'] not in {'Open', 'Hold', 'Close'}
                    or type(value['totalTasks']) is not int or value['totalTasks'] < 0
                    or type(value['completedTasks']) is not int or not 0 <= value['completedTasks'] <= value['totalTasks']):
                raise ValueError('invalid execution metrics')
            pct = value['progressPercent']
            if value['totalTasks'] == 0:
                if pct is not None:
                    raise ValueError('zero tasks must have null progressPercent')
            else:
                if type(pct) is not int or not 0 <= pct <= 100:
                    raise ValueError('invalid progressPercent')

    def verification_applications_search(self, principal, *, application_no=None, product_model=None,
                                         project_name=None, status=None, case_status=None, query=None,
                                         page=1, page_size=20):
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        if len(principal.roles & {'CsitStaff', 'RdApplicant'}) != 1:
            raise AccessDenied('KM_CASE_ACCESS_DENIED')
        if type(page) is not int or not 1 <= page <= 100 or type(page_size) is not int or not 1 <= page_size <= 50:
            raise AccessDenied('KM_LIVE_QUERY_INVALID')
        params = {'subject': principal.subject, 'page': page, 'pageSize': page_size}
        for key, val in (('applicationNo', application_no), ('productModel', product_model),
                         ('projectName', project_name), ('q', query)):
            if val is not None:
                if not isinstance(val, str) or len(val.strip()) > 100:
                    raise AccessDenied('KM_LIVE_QUERY_INVALID')
                if val.strip():
                    params[key] = val.strip()
        if status is not None and str(status).strip():
            s = str(status).strip()
            if s not in {'Draft', 'Submitted', 'Returned', 'Accepted', 'Rejected'}:
                raise AccessDenied('KM_LIVE_QUERY_INVALID')
            params['status'] = s
        if case_status is not None and str(case_status).strip():
            cs = str(case_status).strip()
            if cs not in {'Open', 'Hold', 'Close'}:
                raise AccessDenied('KM_LIVE_QUERY_INVALID')
            params['caseStatus'] = cs
        value = self.get('verification-applications/search', params, stage4_lookup='case')
        item_keys = {
            'applicationNo', 'productModel', 'projectName', 'department', 'applicationStatus',
            'submittedAtUtc', 'acceptedAtUtc', 'returnedAtUtc', 'rejectedAtUtc', 'updatedAtUtc',
            'hasExecutionCase', 'caseStatus', 'totalTasks', 'completedTasks', 'progressPercent',
            'expectedEndDate', 'checkedAtUtc',
        }
        try:
            if (not isinstance(value, dict) or set(value) != {'items', 'page', 'pageSize', 'hasMore', 'checkedAtUtc'}
                    or type(value['page']) is not int or value['page'] != page
                    or type(value['pageSize']) is not int or value['pageSize'] != page_size
                    or type(value['hasMore']) is not bool or not isinstance(value['items'], list)
                    or len(value['items']) > page_size):
                raise ValueError('invalid case search envelope')
            self._parse_utc_ts(value['checkedAtUtc'], fresh=True)
            seen = set()
            for it in value['items']:
                if not isinstance(it, dict) or set(it) != item_keys:
                    raise ValueError('invalid case search item')
                self._validate_case_progress_fields(it)
                if it['applicationNo'] in seen: raise ValueError('duplicate applicationNo')
                seen.add(it['applicationNo'])
        except (KeyError, ValueError, TypeError, AttributeError):
            raise AccessDenied('KM_CASE_AUTHORITY_UNAVAILABLE') from None
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        return value

    def verification_application_progress(self, principal, application_no):
        from urllib.parse import quote
        if not self.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
        if len(principal.roles & {'CsitStaff', 'RdApplicant'}) != 1:
            raise AccessDenied('KM_CASE_ACCESS_DENIED')
        if not isinstance(application_no, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', application_no.strip()):
            raise AccessDenied('KM_LIVE_QUERY_INVALID')
        app_no = application_no.strip()
        value = self.get(
            'verification-applications/' + quote(app_no, safe='') + '/progress',
            {'subject': principal.subject},
            stage4_lookup='case',
        )
        expected_keys = {
            'applicationNo', 'productModel', 'projectName', 'department', 'applicationStatus',
            'submittedAtUtc', 'acceptedAtUtc', 'returnedAtUtc', 'rejectedAtUtc', 'updatedAtUtc',
            'hasExecutionCase', 'caseStatus', 'totalTasks', 'completedTasks', 'progressPercent',
            'expectedEndDate', 'tasks', 'totalTaskCount', 'tasksTruncated', 'checkedAtUtc',
        }
        task_keys = {'taskId', 'taskNo', 'name', 'category', 'status', 'actualCompletionDate'}
        try:
            if (not isinstance(value, dict) or set(value) != expected_keys
                    or value['applicationNo'].casefold() != app_no.casefold()):
                raise ValueError('invalid case progress dto')
            self._validate_case_progress_fields(value)
            tasks = value['tasks']
            if (not isinstance(tasks, list) or len(tasks) > 100
                    or type(value['totalTaskCount']) is not int
                    or value['totalTaskCount'] < len(tasks)
                    or type(value['tasksTruncated']) is not bool
                    or value['tasksTruncated'] != (value['totalTaskCount'] > len(tasks))):
                raise ValueError('invalid tasks envelope')
            if not value['hasExecutionCase'] and (tasks or value['totalTaskCount'] != 0):
                raise ValueError('unprovisioned case cannot have tasks')
            for t in tasks:
                if not isinstance(t, dict) or set(t) != task_keys:
                    raise ValueError('invalid task item')
                UUID(str(t['taskId']))
                for k in ('taskNo', 'name', 'category', 'status'):
                    if not isinstance(t[k], str):
                        raise ValueError('invalid task string')
                self._parse_date_only(t['actualCompletionDate'])
        except (KeyError, ValueError, TypeError, AttributeError):
            raise AccessDenied('KM_CASE_AUTHORITY_UNAVAILABLE') from None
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
