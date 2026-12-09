"""KM application capabilities layered over Control grants and CSIT source ACL.

Only verified CSIT roles classify users. This policy never grants document
access, never promotes a CSIT administrator, and contains no account patterns.
"""
from dataclasses import dataclass
from urllib.parse import urlsplit, parse_qs, unquote
import re
from .knowledge_access import AccessDenied

POLICY_VERSION = 'km-permissions-1'
ALL_ZONES = ('wifi','mobile','broadband','csit','cert','integrations','equipment','lab','admin')
RD_ZONES = ('wifi','mobile','broadband','csit','cert','equipment')
RD_DATA_ZONES = ('wifi','mobile','broadband','csit')
ALIASES = {'verification':'csit','cpe':'mobile','smallcell':'mobile'}

class PermissionDenied(AccessDenied):
    def __init__(self, code, status=403):
        super().__init__(code)
        self.status_code = status

@dataclass(frozen=True)
class Permissions:
    external: bool
    km_role: str

    @classmethod
    def verified(cls, principal, identity):
        roles = principal.roles
        if len(roles & {'CsitStaff','RdApplicant'}) != 1 or identity.get('role') not in {'user','admin'}:
            raise PermissionDenied('KM_ACCESS_UNCONFIRMED')
        if principal.km_role not in {'User','Admin'}:
            raise PermissionDenied('KM_CENTRAL_ACCESS_DENIED')
        return cls('RdApplicant' in roles, principal.km_role.lower())

    @property
    def zones(self): return RD_ZONES if self.external else ALL_ZONES
    @property
    def data_zones(self): return RD_DATA_ZONES if self.external else ALL_ZONES
    @property
    def stamp(self): return [POLICY_VERSION, 'external_rd' if self.external else 'csit_internal', self.km_role]

    def public(self):
        return {'policy_version':POLICY_VERSION, 'user_class':'external_rd' if self.external else 'csit_internal',
                'zones':list(self.zones), 'all_documents':not self.external,
                'equipment_mode':'status_only' if self.external else 'full',
                'maintenance':self.km_role=='admin' and not self.external,
                'limitations':(['certification_authority','equipment_live_authority','external_package_sharing'] if self.external else [])}

    def zone(self, value, *, data=True):
        zone=ALIASES.get(value,value)
        if zone in {'all','hub'}:
            if self.external: raise PermissionDenied('KM_GLOBAL_ACCESS_DENIED')
            return zone
        if zone not in self.zones: raise PermissionDenied('KM_ZONE_ACCESS_DENIED')
        if self.external and data and zone=='equipment': raise PermissionDenied('KM_EQUIPMENT_STATUS_ONLY')
        if self.external and data and zone=='cert': raise PermissionDenied('KM_CERTIFICATION_AUTHORITY_UNAVAILABLE',503)
        return zone

    def page(self, value):
        parsed=urlsplit(value)
        if parsed.scheme or parsed.netloc or '\\' in value or any(x in unquote(parsed.path).split('/') for x in ('.','..')):
            raise PermissionDenied('KM_ROUTE_ACCESS_DENIED')
        path=unquote(parsed.path)
        if path in {'/control-admin.html','/oidc/binding.html','/oidc-binding.html'}:
            raise PermissionDenied('KM_CENTRAL_ACCOUNT_MANAGEMENT_ONLY')
        if path.startswith('/wifi8/') and path!='/wifi8/index.html' and not re.search(r'\.(js|css|svg|png|woff2?)$',path): self.zone('wifi',data=False)
        match=re.match(r'^/zones/([^/]+)(?:/|$)',path)
        if match and not re.search(r'\.(js|css|svg|png|woff2?)$',path):self.zone(match[1],data=False)
        if self.external and path in {'/hub/islands.html','/chat.html','/chat-v2.html','/legacy/','/legacy/index.html','/upload','/admin','/skills','/wifi8-import.html','/control-admin.html','/source-credentials.html','/dev-upload.html','/dev-chat-bridge.js'}:
            raise PermissionDenied('KM_FUNCTION_ACCESS_DENIED')
        if self.external and not path.startswith(('/api/','/_control/api/','/da40/api/','/test/api/')):
            pages={'/','/index.html','/hub','/hub/','/hub/index.html','/wifi8','/wifi8/','/wifi8/index.html','/zones/csit/rca.html'}
            pages.update(f'/zones/{z}{suffix}' for z in self.zones for suffix in ('','/','/index.html'))
            pages.update(f'/zones/{z}{suffix}' for z in ('cpe','smallcell') for suffix in ('','/','/index.html'))
            asset=bool(re.search(r'\.(?:js|css|svg|png|jpe?g|ico|woff2?|ttf)$',path))
            if path not in pages and not asset:raise PermissionDenied('KM_FUNCTION_ACCESS_DENIED')
        if self.external and parsed.fragment=='documents':raise PermissionDenied('KM_GLOBAL_ACCESS_DENIED')
        if path in {'/upload','/admin','/admin/chunks','/admin/report-reviews','/skills','/control-admin.html'} and self.km_role!='admin':
            raise PermissionDenied('KM_MAINTENANCE_ACCESS_DENIED')

    def http(self, path, query='', method='GET', websocket=False):
        self.page(path)
        values=parse_qs(query,keep_blank_values=True)
        if len(values.get('zone',[]))>1:raise PermissionDenied('KM_ZONE_ACCESS_DENIED')
        if websocket:
            match=re.fullmatch(r'/api/(?:zones/([^/]+)|wifi8)/agent/ws',path)
            if not match:raise PermissionDenied('KM_FUNCTION_ACCESS_DENIED')
            self.zone(match[1] or 'wifi');return
        management=path.startswith(('/admin', '/upload', '/api/upload', '/api/ui/upload', '/skills', '/api/skills', '/_control/api/admin', '/api/admin/','/api/agent/v1/reports','/api/wifi8/import','/api/dev-upload/','/da40/api/dev-upload/','/test/api/dev-upload/'))
        management=management or (path in {'/api/wifi8/packages','/api/wifi8/auto-check','/api/wifi8/quality-schedule'} and method not in {'GET','HEAD'})
        delegated=path.startswith(('/api/dev-upload/','/da40/api/dev-upload/','/test/api/dev-upload/')) or path in {'/api/wifi8/packages','/api/wifi8/auto-check','/api/wifi8/quality-schedule'}
        # Installed sidecars/importers retain their own explicit capability or
        # importer checks; general zone membership does not grant them access.
        if management and (self.external or (self.km_role!='admin' and not delegated)):raise PermissionDenied('KM_MAINTENANCE_ACCESS_DENIED')
        # These legacy endpoints do not carry source manifests. A verified
        # session is not permission to proxy raw history, graphs or CSIT data.
        if path.startswith(('/api/legacy/', '/api/csit/', '/api/csit-assistants', '/api/openclaw/', '/api/export/')) or path in {'/ws','/api/files','/files','/api/document','/api/category-files','/api/category-stats','/stats','/hybrid-status'}:
            raise PermissionDenied('KM_SOURCE_AUTHORIZATION_NOT_ADAPTED')
        if not self.external:return
        if path in {'/api/auth/me','/api/auth/logout','/api/keeper/route','/api/knowledge/updates','/api/equipment/status','/api/equipment/search'}:return
        match=re.match(r'^/api/(?:zones/([^/]+)|wifi8)/(.*)$',path)
        if match:
            zone=match[1] or 'wifi';suffix=match[2];self.zone(zone)
            if suffix.startswith(('import','sync','admin','config/update')):raise PermissionDenied('KM_FUNCTION_ACCESS_DENIED')
            return
        if path=='/api/llm/profiles':self.zone(values.get('zone',['hub'])[0]);return
        if path=='/api/knowledge/catalog':self.zone(values.get('zone',['all'])[0]);return
        if path.startswith('/api/knowledge/catalog/snapshot/'):return  # owner, policy stamp and every source revalidated below
        if path in {'/api/knowledge/search','/api/knowledge/analysis'} or path.startswith('/api/knowledge/sources/'):return
        if path.startswith('/api/rca/v1/'):self.zone('csit');return
        raise PermissionDenied('KM_FUNCTION_ACCESS_DENIED')

    def source(self, ref, grant, zones):
        if not self.external:return
        if ref is None:raise PermissionDenied('KM_SOURCE_ACCESS_DENIED')
        if ref.source_type in {'EquipmentAttachment','VendorFile'}:raise PermissionDenied('KM_SOURCE_ACCESS_DENIED')
        if ref.source_type in {'TestReport','VerificationApplicationAttachment'}:
            if grant.scope!='department':raise PermissionDenied('KM_SOURCE_ACCESS_DENIED')
            return  # exact owning department is enforced by AccessContext, without a grant bypass
        if ref.source_type!='DocumentLibraryFile' or grant.scope!='shared' or not zones or not set(zones)<= {'wifi','mobile','broadband'}:raise PermissionDenied('KM_SOURCE_ACCESS_DENIED')


def current_permissions():
    from .knowledge_access import current_access
    value=current_access().permissions
    if value is None:raise PermissionDenied('KM_ACCESS_UNCONFIRMED')
    return value
