"""Data-plane session callback and fail-closed Control DB grant guard."""

from __future__ import annotations

import os
import hashlib
import json
import time
import re
import logging
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ..instance_isolation import configured_instance_id
from ..km_control import ControlAuthenticationError, ControlAuthorizationError, ControlAuthorityUnavailable, ControlError, ControlRegistry, issue_entry_session, verify_entry_session

SESSION_COOKIE = "km_entry_session"
DEFAULT_RETURN_PATH = "/hub/"
ALLOWED_RETURN_PATHS = frozenset({
    "/",
    "/upload",
    "/admin",
    "/admin/chunks",
    "/admin/report-reviews",
    "/skills",
    "/chat-v2.html",
    "/wifi8/",  # WiFi workspace; its in-page route (#/ai) is restored by the page itself
    "/hub/",
    "/hub/islands.html", "/zones/csit/rca.html", "/legacy/", "/legacy/index.html",
    "/chat.html", "/wifi8-import.html", "/source-credentials.html", "/control-admin.html",
    *(f"/zones/{zone}/" for zone in ("csit", "mobile", "broadband", "cert", "integrations", "equipment", "lab", "admin", "cpe", "smallcell")),
})
# Only health and the one-time entry callback are public.  Nginx serves the
# login page; every data-bearing HTTP route is authenticated here as well.
PUBLIC_PATHS = frozenset({"/health", "/api/auth/callback", "/api/auth/login-url"})
auth_router = APIRouter(prefix="/api/auth", tags=["KM data-plane authorization"])


def safe_return_path(value: str | None) -> str:
    """Return only a same-origin, known KM frontend path after login."""
    if not value:
        return DEFAULT_RETURN_PATH
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or parsed.query or parsed.path not in ALLOWED_RETURN_PATHS:
        return DEFAULT_RETURN_PATH
    if parsed.fragment and not re.fullmatch(r'/?[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*',parsed.fragment):return DEFAULT_RETURN_PATH
    return parsed.path+('#'+parsed.fragment if parsed.fragment else '')


def _instance_id() -> str:
    value = configured_instance_id()
    if not value:
        raise HTTPException(status_code=503, detail="KM instance isolation is not configured")
    return value


def _identity(request: Request) -> dict:
    identity = getattr(request.state, "km_identity", None)
    if not identity:
        raise HTTPException(status_code=401, detail="KM login required")
    return identity


class InstanceAuthMiddleware:
    """One source-aware boundary for HTTP, WebSockets and nginx page guards."""
    def __init__(self, app): self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] not in {'http','websocket'}:
            return await self.app(scope, receive, send)
        from ..knowledge_access import AccessDenied, knowledge_scope, source_context
        from ..km_permissions import PermissionDenied
        request_started=time.monotonic()
        websocket=scope['type']=='websocket'; started=False
        async def reject(status, detail):
            logging.getLogger('km.auth').info('request_denied status=%s code=%s path=%s',status,detail,re.sub(r'[0-9a-f-]{36}','<task>',scope['path']))
            if websocket:return await send({'type':'websocket.close','code':4401 if status==401 else 4403,'reason':detail})
            if started:return await send({'type':'http.response.body','body':b'','more_body':False})
            return await JSONResponse({'detail':detail},status,headers={'Cache-Control':'no-store'})(scope,receive,send)
        path=scope['path']
        if path in PUBLIC_PATHS or path=='/api/auth/logout':
            return await self.app(scope,receive,send)
        instance=configured_instance_id()
        if not instance:return await reject(503,'KM_INSTANCE_AUTHORITY_UNAVAILABLE')
        connection=HTTPConnection(scope)
        auth_started=time.monotonic()
        try:
            claims=verify_entry_session(connection.cookies.get(SESSION_COOKIE,''),instance)
            registry=ControlRegistry.from_environment()
            await run_in_threadpool(registry.validate_entry_claims,claims['sub'],instance,claims['role'],claims['epoch'],claims)
            context=await run_in_threadpool(source_context,claims)
            policy=context.permissions
            policy.http(path,scope.get('query_string',b'').decode('utf-8','strict'),scope.get('method','GET'),websocket)
            original=connection.headers.get('x-km-original-uri')
            if original:
                target=urlsplit(original)
                if target.scheme or target.netloc:raise PermissionDenied('KM_ROUTE_ACCESS_DENIED')
                if target.path.startswith(('/api/','/da40/api/','/test/api/')):policy.http(target.path,target.query)
                else:policy.page(original)
            if websocket:
                origin=connection.headers.get('origin','')
                allowed={os.getenv(k,'').rstrip('/') for k in ('KM_CONTROL_PUBLIC_ORIGIN','KM_DEV_PUBLIC_ORIGIN')}
                if not origin.startswith('https://') or origin.rstrip('/') not in allowed:
                    raise PermissionDenied('KM_WEBSOCKET_ORIGIN_DENIED')
            scope.setdefault('state',{})['km_identity']=claims
            scope['state']['km_permissions']=policy
            scope['state']['km_auth_ms']=round((time.monotonic()-auth_started)*1000,2)
            # Route legacy WiFi answering/retrieval through the source-aware
            # engine. RD cannot reach the unapproved outside-package readers.
            if path.startswith('/api/wifi8/'):
                suffix=path.removeprefix('/api/wifi8/')
                if policy.external or suffix.startswith(('agent','search','graph','files')):
                    scope={**scope,'path':'/api/zones/wifi/'+suffix}
            with knowledge_scope(context):
                response_auth_ms=0;response_auth_calls=0;response_status=None
                async def guarded(message):
                    nonlocal started,response_auth_ms,response_auth_calls,response_status
                    if message['type'] in {'http.response.start','http.response.body','websocket.send'}:
                        check_started=time.monotonic()
                        await run_in_threadpool(context.revalidate)
                        response_auth_ms+=(time.monotonic()-check_started)*1000;response_auth_calls+=1
                    if message['type']=='http.response.start':
                        response_status=message['status']
                        started=True
                        message={**message,'headers':[h for h in message.get('headers',[]) if h[0].lower()!=b'cache-control']+[(b'cache-control',b'private, no-store')]}
                    await send(message)
                try:return await self.app(scope,receive,guarded)
                finally:
                    if re.fullmatch(r'/api/(?:wifi8|zones/[^/]+)/agent(?:/[0-9a-f-]{36})?',path):
                        logging.getLogger('km.performance').info('request_performance %s',json.dumps(dict(kind='result' if path.rsplit('/',1)[-1]!='agent' else 'submit',task_id=path.rsplit('/',1)[-1] if path.rsplit('/',1)[-1]!='agent' else None,status=response_status,request_ms=round((time.monotonic()-request_started)*1000,2),request_auth_ms=scope['state']['km_auth_ms'],response_auth_ms=round(response_auth_ms,2),response_auth_calls=response_auth_calls)))
        except ControlAuthorityUnavailable:return await reject(503,'KM_CENTRAL_AUTHORITY_UNAVAILABLE')
        except ControlAuthenticationError:return await reject(401,'KM_SESSION_EXPIRED')
        except ControlAuthorizationError:return await reject(403,'KM_CENTRAL_AUTHORIZATION_DENIED')
        except ControlError:return await reject(503,'KM_CENTRAL_AUTHORITY_UNAVAILABLE')
        except AccessDenied as exc:return await reject(503 if any(word in str(exc) for word in ('UNAVAILABLE','UNCONFIRMED')) else getattr(exc,'status_code',403),str(exc))
        except (UnicodeError,ValueError):return await reject(403,'KM_ROUTE_ACCESS_DENIED')


@auth_router.get("/login-url")
async def login_url():
    origin = os.getenv("KM_CONTROL_PUBLIC_ORIGIN", "").rstrip("/")
    if not origin.startswith("https://"):
        raise HTTPException(status_code=503, detail="KM Control origin is not configured")
    return {"login_url": origin + "/control-login.html"}


@auth_router.get("/callback")
async def callback(code: str, return_to: str | None = None):
    instance_id = _instance_id()
    try:
        user, role, authority = ControlRegistry.from_environment().consume_central_login_code(code, instance_id)
        response = RedirectResponse(url=safe_return_path(return_to), status_code=303)
        response.set_cookie(SESSION_COOKIE, issue_entry_session(user.user_id, instance_id, role, user.session_epoch, authority), httponly=True, secure=True, samesite="strict", max_age=15 * 60, path="/")
        return response
    except (ControlError, ControlAuthenticationError, ControlAuthorizationError):
        raise HTTPException(status_code=401, detail="invalid or expired KM entry code")


@auth_router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"status": "logged_out"}


@auth_router.get("/me")
async def me(request: Request):
    identity = _identity(request)
    receipt=hashlib.sha256(json.dumps([identity['sub'],identity.get('identity_issuer'),identity.get('identity_profile'),identity.get('policy_receipt'),os.getenv('KM_DEPLOYMENT_ID')],sort_keys=True).encode()).hexdigest()
    return {"user_id": identity["sub"], "instance_id": identity["instance_id"], "role": identity["role"], "conversation_scope":receipt, "permissions": request.state.km_permissions.public()}


# Only the contracted live projection; no full-asset fallback.
equipment_router = APIRouter(prefix='/api/equipment', tags=['Equipment status'])

from datetime import datetime
from pydantic import BaseModel, Field

class EquipmentStatusView(BaseModel):
    """KM response allowlist, not an assumed upstream asset DTO."""
    equipment_id: str
    name: str
    model: str = ''
    in_use: bool | None = None
    custodian: str | None = None
    checked_at: datetime | None = None
    borrowed_until: datetime | None = None

class EquipmentStatusResponse(BaseModel):
    items: list[EquipmentStatusView] = Field(default_factory=list)

class EquipmentSearchItem(BaseModel):
    model_config = {'extra':'forbid'}
    equipmentId: str
    equipmentName: str
    model: str | None
    checkedAtUtc: datetime

class EquipmentSearchResponse(BaseModel):
    model_config = {'extra':'forbid'}
    items: list[EquipmentSearchItem]
    page: int
    pageSize: int
    hasMore: bool

@equipment_router.get('/search', response_model=EquipmentSearchResponse)
async def equipment_search(request: Request, q: str, page: int = 1, pageSize: int = 20):
    _identity(request)
    if (set(request.query_params)-{'q','page','pageSize'}
        or any(len(request.query_params.getlist(k))!=1 for k in request.query_params)):
        raise HTTPException(422,'KM_EQUIPMENT_QUERY_REQUIRED')
    from ..knowledge_access import current_access, AccessDenied
    from ..csit_access import authority_client
    context=current_access()
    try:
        context.revalidate()
        value=await run_in_threadpool(authority_client().equipment_search,context.principal,q,page,pageSize)
        context.revalidate()
        return value
    except AccessDenied as exc:
        if str(exc) in {'KM_SUBJECT_REVOKED','KM_EQUIPMENT_ACCESS_DENIED'}: raise HTTPException(403,str(exc)) from None
        if str(exc)=='KM_EQUIPMENT_QUERY_REQUIRED': raise HTTPException(422,str(exc)) from None
        raise HTTPException(503,'目前無法確認（KM_EQUIPMENT_AUTHORITY_UNAVAILABLE）') from None

@equipment_router.get('/status', response_model=EquipmentStatusResponse, response_model_exclude_unset=True)
async def equipment_status(request: Request, query: str = ''):
    _identity(request)
    if set(request.query_params) - {'query'} or len(request.query_params.getlist('query')) > 1:
        raise HTTPException(422, 'KM_EQUIPMENT_ID_REQUIRED')
    from ..knowledge_access import current_access, AccessDenied
    from ..csit_access import authority_client
    context = current_access()
    try:
        context.revalidate()
        value = await run_in_threadpool(authority_client().equipment_status, context.principal, query.strip())
        context.revalidate()
        return {'items':[dict(equipment_id=value['equipmentId'], name=value['equipmentName'],
            model=value['model'] or '', in_use=value['isInUse'], custodian=value['custodian'], checked_at=value['checkedAtUtc'],
            **({'borrowed_until':value['borrowedUntilUtc']} if not context.permissions.external and 'borrowedUntilUtc' in value else {}))]}
    except AccessDenied as exc:
        if str(exc) in {'KM_SUBJECT_REVOKED','KM_EQUIPMENT_ACCESS_DENIED'}: raise HTTPException(403,str(exc)) from None
        if str(exc)=='KM_EQUIPMENT_ID_REQUIRED': raise HTTPException(422,str(exc)) from None
        raise HTTPException(503, '目前無法確認（KM_EQUIPMENT_AUTHORITY_UNAVAILABLE）') from None


router = APIRouter()
router.include_router(auth_router)
router.include_router(equipment_router)
