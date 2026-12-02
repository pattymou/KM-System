"""Source-authoritative knowledge access. Missing authority always denies access.

ResourceGrant is an internal projection, NOT a new CSIT wire contract. Only an
adapter verified against the source contract may supply it; index payloads,
classification and model-extracted metadata are never authorization evidence.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Callable
from uuid import UUID


class AccessDenied(RuntimeError):
    pass


@dataclass(frozen=True)
class Principal:
    issuer: str
    subject: str
    account: str
    department: str
    roles: frozenset[str]
    security_version: int
    authorization_version: int

    @classmethod
    def from_verified_claims(cls, issuer, subject, profile):
        try:
            UUID(subject)
            roles = frozenset(profile["csit_roles"].split())
            department = profile["department"].strip()
            account = profile["account"].strip().lower()
            versions = [profile[k] for k in ("security_version", "authorization_version")]
            if (not issuer.startswith("https://") or not account or not department
                    or len(roles & {"RdApplicant", "CsitStaff"}) != 1
                    or not roles <= {"RdApplicant", "CsitStaff", "Admin"}
                    or ("Admin" in roles and "CsitStaff" not in roles)
                    or any(type(v) not in (int, str) or not str(v).isdigit() for v in versions)):
                raise ValueError()
            return cls(issuer, subject, account, department, roles, *map(int, versions))
        except (KeyError, TypeError, ValueError, AttributeError):
            raise AccessDenied("KM_SUBJECT_AUTHORITY_UNAVAILABLE") from None


@dataclass(frozen=True)
class ResourceGrant:
    source_key: str
    revision: str
    scope: str                 # shared, department, csit_internal
    department: str
    source_allows: bool
    active: bool
    current: bool
    policy_version: str
    report: bool = False       # includes Benchmark, RCA and derived report data


@dataclass(frozen=True)
class AccessContext:
    principal: Principal
    verify_subject: Callable[[Principal], bool]
    resolve: Callable[[Principal, str, str], ResourceGrant | None]

    def require(self, source_key: str, revision: str) -> ResourceGrant:
        p = self.principal
        if not self.verify_subject(p):
            raise AccessDenied("KM_SUBJECT_REVOKED")
        grant = self.resolve(p, source_key, revision)
        if (grant is None or grant.source_key != source_key or grant.revision != revision
                or grant.source_allows is not True or grant.active is not True
                or grant.current is not True or not grant.policy_version
                or grant.scope not in {"shared", "department", "csit_internal"}):
            raise AccessDenied("KM_SOURCE_ACCESS_DENIED")
        # Reports and every derived result keep their exact source department.
        if grant.report or grant.scope == "department":
            allowed = bool(grant.department) and grant.department == p.department
        elif grant.scope == "shared":
            allowed = True     # explicit source approval, never a technology label
        elif grant.scope == "csit_internal":
            allowed = "CsitStaff" in p.roles
        else:
            allowed = False
        if not allowed:
            raise AccessDenied("KM_DEPARTMENT_ACCESS_DENIED")
        return grant


_context: ContextVar[AccessContext | None] = ContextVar("km_knowledge_access", default=None)


def current_access() -> AccessContext:
    context = _context.get()
    if context is None:
        raise AccessDenied("KM_SOURCE_ACL_UNAVAILABLE")
    return context


@contextmanager
def knowledge_scope(context: AccessContext):
    token = _context.set(context)
    try:
        yield context
    finally:
        _context.reset(token)


def permits(source_key, revision):
    try:
        current_access().require(source_key, revision)
        return True
    except AccessDenied:
        return False


def subject_stamp():
    p = current_access().principal
    return [p.issuer, p.subject, p.security_version, p.authorization_version]


def revalidate_result(value):
    if value.get("_authority_subject") != subject_stamp():
        raise AccessDenied("KM_CACHED_AUTHORITY_STALE")
    for source_key, revision in value.get("_authority_sources", []):
        current_access().require(source_key, revision)
    if not current_access().verify_subject(current_access().principal):
        raise AccessDenied("KM_SUBJECT_REVOKED")
    return value


def source_context(_identity):
    # CSIT DEV's current delivery contract has no authoritative resource ACL or
    # revocation adapter. Do not invent one or interpret analysis output as ACL.
    raise AccessDenied("KM_SOURCE_ACL_UNAVAILABLE")
