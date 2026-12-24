"""Source-authoritative knowledge access. Missing authority always denies access.

ResourceGrant is an internal projection, NOT a new CSIT wire contract. Only an
adapter verified against the source contract may supply it; index payloads,
classification and model-extracted metadata are never authorization evidence.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Callable
from uuid import UUID
from .query_metrics import measured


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
    km_role: str | None = None
    km_authorization_version: int | None = None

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
            km_role, km_version = profile.get('km_role'), profile.get('km_authorization_version')
            if (km_role is None) != (km_version is None): raise ValueError()
            if km_role is not None and (km_role not in {'User','Admin'} or type(km_version) not in (int,str)
                                       or not str(km_version).isdigit() or int(km_version)<1): raise ValueError()
            return cls(issuer, subject, account, department, roles, *map(int, versions), km_role,
                       int(km_version) if km_version is not None else None)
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
    explicit_grant: bool = False
    compilation: str | None = None


@dataclass(frozen=True)
class AccessContext:
    principal: Principal
    verify_subject: Callable[[Principal], bool]
    resolve: Callable[[Principal, str, str], ResourceGrant | None]
    references: dict = field(default_factory=dict, compare=False)
    dependencies: set = field(default_factory=set, compare=False)
    generations: dict = field(default_factory=dict, compare=False)
    permissions: object | None = field(default=None, compare=False)
    resolve_zones: Callable | None = field(default=None, compare=False)

    external_dependencies: dict = field(default_factory=dict, compare=False)
    deployment_receipt: str | None = None
    compilations: dict = field(default_factory=dict, compare=False)

    def register(self, source_key, revision, reference):
        old = self.references.get((source_key, revision))
        if old is not None and old != reference:
            raise AccessDenied("KM_SOURCE_REFERENCE_CONFLICT")
        self.references[source_key, revision] = reference

    def register_payload(self, source_key, revision, payload, source_type=None):
        from .csit_access import ResourceRef
        kind = payload.get("source_type") or source_type
        did = payload.get("document_id") or payload.get("document_file_id")
        version = payload.get("document_version") or 1
        if payload.get("source_record_id"):
            did, _, suffix = payload["source_record_id"].rpartition(":v")
            version = int(suffix)
        self.register(source_key, revision, ResourceRef(str(did), int(version), kind, payload.get("source_entity_id")))

    @measured('authority_acl')
    def revalidate(self, extra_sources=()):
        if not self.verify_subject(self.principal):
            raise AccessDenied("KM_SUBJECT_REVOKED")
        from .external_sharing import revalidate
        revalidate(self.external_dependencies)
        targets = list(dict.fromkeys((*self.dependencies, *((k, r) for k, r in extra_sources))))
        for source_key, revision in targets:
            self._require(source_key, revision, verify_subject=False)
        # Every source policy above is fresh. Fence revocation during the batch,
        # without fetching the same central identity again for each source.
        if (targets or self.external_dependencies) and not self.verify_subject(self.principal):
            raise AccessDenied("KM_SUBJECT_REVOKED")

    @measured('authority_acl')
    def require_all(self, sources):
        """Freshly authorize a batch of unique sources with entry/exit subject fencing."""
        targets = list(dict.fromkeys((k, r) for k, r in sources))
        if not self.verify_subject(self.principal):
            raise AccessDenied("KM_SUBJECT_REVOKED")
        grants = {}
        for source_key, revision in targets:
            grants[source_key, revision] = self._require(source_key, revision, verify_subject=False)
        if targets and not self.verify_subject(self.principal):
            raise AccessDenied("KM_SUBJECT_REVOKED")
        return grants

    @contextmanager
    def egress_verified(self):
        """Mark one immediately-following model egress call as just-revalidated for this exact context."""
        token = _egress_revalidated.set(self)
        try:
            yield
        finally:
            _egress_revalidated.reset(token)

    @measured('source_acl')
    def require(self, source_key: str, revision: str) -> ResourceGrant:
        return self._require(source_key, revision)

    @measured('source_policy_check')
    def _require(self, source_key: str, revision: str, *, verify_subject=True) -> ResourceGrant:
        check=_execution_check.get()
        if check is not None:check()
        p = self.principal
        if verify_subject and not self.verify_subject(p):
            raise AccessDenied("KM_SUBJECT_REVOKED")
        grant = self.resolve(p, source_key, revision)
        if (grant is None or grant.source_key != source_key or grant.revision != revision
                or grant.source_allows is not True or grant.active is not True
                or grant.current is not True or not grant.policy_version
                or grant.scope not in {"shared", "department", "csit_internal"}):
            raise AccessDenied("KM_SOURCE_ACCESS_DENIED")
        if self.permissions is not None:
            ref = self.references.get((source_key, revision))
            if self.permissions.external and ref and ref.source_type == 'DocumentLibraryFile' and self.resolve_zones is None:raise AccessDenied('KM_SOURCE_SCOPE_UNAVAILABLE')
            zones = self.resolve_zones(source_key, revision, ref) if self.permissions.external and ref and ref.source_type == 'DocumentLibraryFile' else ()
            self.permissions.source(ref, grant, zones)
        # Reports and every derived result keep their exact source department.
        protected = grant.report or (self.permissions is not None and self.permissions.external and self.references.get((source_key, revision)) is not None and self.references[source_key,revision].source_type == "VerificationApplicationAttachment")
        if protected or grant.scope == "department":
            allowed = bool(grant.department) and grant.department.strip().casefold() == p.department.strip().casefold()
            if not protected:
                allowed = allowed or grant.explicit_grant
        elif grant.scope == "shared":
            allowed = True     # explicit source approval, never a technology label
        elif grant.scope == "csit_internal":
            allowed = "CsitStaff" in p.roles
        else:
            allowed = False
        if not allowed:
            raise AccessDenied("KM_DEPARTMENT_ACCESS_DENIED")
        previous = self.generations.setdefault((source_key, revision), grant.policy_version)
        if previous != grant.policy_version:
            raise AccessDenied("KM_SOURCE_GENERATION_CHANGED")
        self.dependencies.add((source_key, revision))
        self.compilations[source_key,revision]=grant.compilation
        return grant


_execution_check=ContextVar('km_source_execution_check',default=None)
_egress_revalidated=ContextVar('km_egress_revalidated',default=None)
_central_verified=ContextVar('km_central_verified',default=None)


def consume_egress_verified(context: AccessContext) -> bool:
    if _egress_revalidated.get() is context:
        _egress_revalidated.set(None)
        return True
    return False


def consume_central_verified(base_url: str, principal: Principal) -> bool:
    entry = _central_verified.get()
    if entry is not None and entry == (base_url, principal):
        _central_verified.set(None)
        return True
    return False


_context: ContextVar[AccessContext | None] = ContextVar("km_knowledge_access", default=None)


def current_access() -> AccessContext:
    context = _context.get()
    if context is None:
        raise AccessDenied("KM_SOURCE_ACL_UNAVAILABLE")
    return context


def compilation_visible(source_key, revision, payload):
    """Call only after require(). Old readers ignore all Superseded shadow points."""
    context=current_access()
    if (source_key,revision) not in context.dependencies:raise AccessDenied('KM_SOURCE_ACL_UNAVAILABLE')
    return (payload.get('index_state')!='Deleted' and
            payload.get('compilation_revision')==context.compilations.get((source_key,revision)) and
            (bool(payload.get('compilation_revision')) or payload.get('index_state')!='Superseded'))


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
    return ["shared-identity-km-v1", p.issuer, p.subject, p.security_version, p.authorization_version, p.km_role, p.km_authorization_version]


def revalidate_result(value):
    policy = current_access().permissions
    if policy is not None and value.get('_km_permissions') != policy.stamp:
        raise AccessDenied('KM_CACHED_SCOPE_STALE')
    if value.get("_authority_subject") != subject_stamp():
        raise AccessDenied("KM_CACHED_AUTHORITY_STALE")
    if any(not isinstance(value.get(k),list) for k in ('_authority_sources','_authority_references','_authority_generations')):
        raise AccessDenied('KM_CACHED_SOURCE_MANIFEST_REQUIRED')
    from .external_sharing import revalidate
    external={(key,fingerprint):version for key,fingerprint,version in value.get('_external_sharing',[])}
    revalidate(external)
    current_access().external_dependencies.update(external)
    from .csit_access import ResourceRef
    for key, revision, ref in value.get("_authority_references", []):
        current_access().register(key, revision, ResourceRef(**ref))
    generations={(key,revision):version for key,revision,version in value.get('_authority_generations',[])}
    sources=list(dict.fromkeys((source_key,revision) for source_key,revision in value.get("_authority_sources", [])))
    grants=current_access().require_all(sources)
    for source_key, revision in sources:
        grant=grants[source_key, revision]
        if (source_key,revision) not in generations or generations[source_key,revision]!=grant.policy_version:
            raise AccessDenied('KM_CACHED_SOURCE_GENERATION_STALE')
    if value.get("_authority_userfiles"):
        from .web_api.wifi8_routes import _user_file_store
        for file_id, digest in value["_authority_userfiles"]:
            record = _user_file_store().get(value["owner"], file_id)
            if not record or record.get("sha256") != digest:
                raise AccessDenied("KM_USER_FILE_REVOKED")
        if not current_access().verify_subject(current_access().principal):
            raise AccessDenied("KM_SUBJECT_REVOKED")
    return value


def source_context(identity):
    from .km_control import ControlRegistry, ControlAuthorityUnavailable
    from .central_identity import principal_from_session
    from .csit_access import authority_client
    principal=principal_from_session(identity)
    client=authority_client()
    if not client.verify(principal): raise AccessDenied('KM_SUBJECT_REVOKED')
    registry=ControlRegistry.from_environment()
    token=_central_verified.set((getattr(client,'base',None),principal))
    try:
        registry.validate_entry_claims(identity['sub'],identity['instance_id'],identity['role'],identity['epoch'],identity)
    except ControlAuthorityUnavailable:
        raise AccessDenied('KM_SUBJECT_AUTHORITY_UNAVAILABLE') from None
    except (KeyError,RuntimeError) as exc:
        raise AccessDenied('KM_SYSTEM_ACCESS_DENIED') from exc
    finally:
        _central_verified.reset(token)
    def resolve(who,key,revision):
        ref=context.references.get((key,revision))
        if ref is None: raise AccessDenied('KM_SOURCE_REFERENCE_REQUIRED')
        return client.grant(who,ref,key,revision)
    def verify(who):
        from .km_control import ControlError
        try:
            if who!=principal_from_session(identity) or not client.verify(who):
                return False
            tok=_central_verified.set((getattr(client,'base',None),who))
            try:
                ControlRegistry.from_environment().validate_entry_claims(
                    identity['sub'],identity['instance_id'],identity['role'],identity['epoch'],identity)
            finally:
                _central_verified.reset(tok)
            return True
        except ControlAuthorityUnavailable:
            raise AccessDenied('KM_SUBJECT_AUTHORITY_UNAVAILABLE') from None
        except AccessDenied as exc:
            if 'UNAVAILABLE' in str(exc):raise
            return False
        except ControlError: return False
    from .km_permissions import Permissions
    permissions=Permissions.verified(principal,identity)
    scope_cache={}
    def zones(key,revision,reference):
        compilation=client.publication.compilation(reference) if client.publication else None
        cache_key=(key,revision,compilation)
        if cache_key not in scope_cache:
            from .web_api.zone_routes import _catalog
            scope_cache[cache_key]=_catalog().source_zones(key,reference,compilation)
        return scope_cache[cache_key]
    context=AccessContext(principal,verify,resolve,permissions=permissions,resolve_zones=zones,deployment_receipt=identity.get('policy_receipt'))
    return context
