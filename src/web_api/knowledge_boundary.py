"""Fail-closed isolated DEV boundary, including legacy APIs and WebSockets."""
from pathlib import Path
import re
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from ..knowledge_access import AccessDenied, knowledge_scope, source_context
from ..km_control import ControlRegistry, ControlError, ControlAuthenticationError, ControlAuthorizationError, ControlAuthorityUnavailable, verify_entry_session
from ..instance_isolation import configured_instance_id
from .instance_auth_routes import PUBLIC_PATHS, SESSION_COOKIE


async def source_authorization(connection: HTTPConnection):
    """Reuse Control and CSIT authority on zone routes in every KM entrypoint."""
    from fastapi import HTTPException, WebSocketException
    from ..knowledge_access import _context
    websocket = connection.scope['type'] == 'websocket'

    def denied(status, detail):
        if websocket:
            return WebSocketException(code=4401 if status == 401 else 4403, reason=detail)
        return HTTPException(status_code=status, detail=detail)

    try:
        context = _context.get()
        if context is None:
            # Never treat the legacy anonymous identity as a verified user.
            instance = configured_instance_id()
            identity = verify_entry_session(connection.cookies.get(SESSION_COOKIE, ''), instance)
            registry = ControlRegistry.from_environment()
            await run_in_threadpool(registry.validate_entry_claims, identity['sub'], instance, identity['role'], identity['epoch'], identity)
            connection.state.km_identity = identity
            if websocket:
                from urllib.parse import urlsplit
                origin = urlsplit(connection.headers.get('origin', ''))
                if origin.scheme != 'https' or origin.netloc != connection.headers.get('host'):
                    raise denied(403, 'Same-origin KM WebSocket required')
            context = await run_in_threadpool(source_context, identity)
        with knowledge_scope(context):
            await run_in_threadpool(context.revalidate)
            yield
            await run_in_threadpool(context.revalidate)
    except ControlAuthorityUnavailable:
        raise denied(503, 'KM_CENTRAL_AUTHORITY_UNAVAILABLE') from None
    except ControlAuthenticationError:
        raise denied(401, 'KM instance authorization required') from None
    except ControlAuthorizationError:
        raise denied(403, 'KM_CENTRAL_AUTHORIZATION_DENIED') from None
    except ControlError:
        raise denied(503, 'KM_CENTRAL_AUTHORITY_UNAVAILABLE') from None
    except AccessDenied as exc:
        raise denied(503 if 'UNAVAILABLE' in str(exc) else 403, str(exc)) from None


class KnowledgeBoundary:
    def __init__(self, app, context_factory=source_context, frontend="/app/frontend"):
        self.app, self.context_factory, self.frontend = app, context_factory, Path(frontend)

    async def __call__(self, scope, receive, send):
        # Reuse one ACL implementation for the older Wi-Fi frontend contract.
        if scope.get('path','').startswith('/api/wifi8/'):
            scope={**scope,'path':'/api/zones/wifi/'+scope['path'].removeprefix('/api/wifi8/')}
        websocket=scope["type"]=="websocket"
        if websocket:
            import os
            headers=dict(scope.get('headers',[]))
            if headers.get(b'origin',b'').decode()!=os.environ.get('KM_DEV_PUBLIC_ORIGIN'):
                return await send({'type':'websocket.close','code':4403})
        if websocket and not re.fullmatch(r"/api/zones/[^/]+/agent/ws",scope['path']):
            # Never proxy an unscoped legacy gateway/history socket.
            await send({"type": "websocket.close", "code": 4403})
            return
        if scope["type"] not in {"http","websocket"}:
            return await self.app(scope, receive, send)
        path = scope["path"]
        static = (self.frontend / path.lstrip("/")).resolve()
        if static.is_dir():static=(static/'index.html').resolve()
        is_asset = not path.startswith(("/api/", "/ws")) and static.is_relative_to(self.frontend.resolve()) and static.is_file()
        if path in PUBLIC_PATHS or path in {"/api/auth/me", "/api/auth/logout", "/api/v1/version"} or is_asset:
            return await self.app(scope, receive, send)
        request = HTTPConnection(scope)
        try:
            instance = configured_instance_id()
            identity = verify_entry_session(request.cookies.get(SESSION_COOKIE, ""), instance)
            ControlRegistry.from_environment().validate_entry_claims(identity["sub"], instance, identity["role"], identity["epoch"], identity)
            scope.setdefault('state',{})['km_identity']=identity
        except ControlError as exc:
            status=503 if isinstance(exc,ControlAuthorityUnavailable) else 401 if isinstance(exc,ControlAuthenticationError) else 403 if isinstance(exc,ControlAuthorizationError) else 503
            if websocket:return await send({"type":"websocket.close","code":4401 if status==401 else 4403})
            return await JSONResponse({"detail": 'KM_CENTRAL_AUTHORITY_UNAVAILABLE' if status==503 else 'KM_SESSION_EXPIRED' if status==401 else 'KM_CENTRAL_AUTHORIZATION_DENIED'},status)(scope, receive, send)
        # Unadapted SQL, graph, CSIT proxy, file/export, WiFi and global history
        # routes cannot bypass the common gate via a different URL.
        adapted = (re.fullmatch(r"/api/zones/[^/]+/(?:overview|feed|search|graph|equipment/[^/]+/analyses|documents(?:/.*)?|files(?:/.*)?|conversations/[0-9a-f-]{36}(?:/requests/[0-9a-f-]{36})?|agent-feedback/options|agent(?:/[^/]+(?:/events|/feedback)?)?)", path)
                   or path.startswith('/api/rca/v1/') or path=='/api/llm/profiles')
        if not adapted:
            return await JSONResponse({"detail": "KM_SOURCE_AUTHORIZATION_NOT_ADAPTED"}, 403)(scope, receive, send)
        try:
            context = await run_in_threadpool(self.context_factory,identity)
            with knowledge_scope(context):
                async def guarded_send(message):
                    if message['type'] in {'http.response.start','http.response.body','websocket.send'}:
                        await run_in_threadpool(context.revalidate)
                    if message['type']=='http.response.start':
                        nonlocal started
                        started=True
                        headers=[h for h in message.get('headers',[]) if h[0].lower()!=b'cache-control']
                        message={**message,'headers':headers+[(b'cache-control',b'no-store')]}
                    await send(message)
                started=False
                return await self.app(scope, receive, guarded_send)
        except AccessDenied as exc:
            if websocket:return await send({'type':'websocket.close','code':4403})
            if locals().get('started'):
                return await send({'type':'http.response.body','body':b'','more_body':False})
            return await JSONResponse({"detail": str(exc)},503 if 'UNAVAILABLE' in str(exc) else 403)(scope, receive, send)
