"""Fail-closed isolated DEV boundary, including legacy APIs and WebSockets."""
from pathlib import Path
import re
from starlette.requests import Request
from starlette.responses import JSONResponse
from ..knowledge_access import AccessDenied, knowledge_scope, source_context
from ..km_control import ControlRegistry, ControlError, verify_entry_session
from ..instance_isolation import configured_instance_id
from .instance_auth_routes import PUBLIC_PATHS, SESSION_COOKIE


class KnowledgeBoundary:
    def __init__(self, app, context_factory=source_context, frontend="/app/frontend"):
        self.app, self.context_factory, self.frontend = app, context_factory, Path(frontend)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            # Legacy chat/history sockets have no source-authority adapter.
            await send({"type": "websocket.close", "code": 4403})
            return
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        static = (self.frontend / path.lstrip("/")).resolve()
        is_asset = not path.startswith(("/api/", "/ws")) and static.is_relative_to(self.frontend.resolve()) and static.is_file()
        if path in PUBLIC_PATHS or path in {"/api/auth/me", "/api/auth/logout", "/api/v1/version"} or is_asset:
            return await self.app(scope, receive, send)
        request = Request(scope)
        try:
            instance = configured_instance_id()
            identity = verify_entry_session(request.cookies.get(SESSION_COOKIE, ""), instance)
            ControlRegistry.from_environment().validate_entry_claims(identity["sub"], instance, identity["role"], identity["epoch"])
        except ControlError:
            return await JSONResponse({"detail": "KM instance authorization required"}, 401)(scope, receive, send)
        # Unadapted SQL, graph, CSIT proxy, file/export, WiFi and global history
        # routes cannot bypass the common gate via a different URL.
        adapted = re.fullmatch(r"/api/zones/[^/]+/(?:overview|feed|search|documents(?:/.*)?|agent(?:/[^/]+(?:/events)?)?)", path)
        if not adapted:
            return await JSONResponse({"detail": "KM_SOURCE_AUTHORIZATION_NOT_ADAPTED"}, 403)(scope, receive, send)
        try:
            context = self.context_factory(identity)
            with knowledge_scope(context):
                return await self.app(scope, receive, send)
        except AccessDenied as exc:
            return await JSONResponse({"detail": str(exc)}, 403)(scope, receive, send)
