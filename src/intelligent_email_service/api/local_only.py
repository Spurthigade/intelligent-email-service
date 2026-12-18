from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOCAL_HOSTS = {"localhost", "127.0.0.1"}
# Google redirects the browser here, so it is always a cross-site request.
OAUTH_CALLBACK = "/auth/callback"


class LocalOnlyMiddleware:
    """Refuses requests that another website makes through the user's browser.

    The Host check stops DNS rebinding; the origin checks stop cross-site requests.
    """

    def __init__(self, app: ASGIApp, frontend_url: str) -> None:
        self._app = app
        self._frontend_origin = frontend_url.rstrip("/")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not self._allowed(scope):
            response = JSONResponse({"detail": "Forbidden"}, status_code=403)
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _allowed(self, scope: Scope) -> bool:
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        if urlsplit(f"//{host}").hostname not in LOCAL_HOSTS:
            return False
        if scope["path"] == OAUTH_CALLBACK:
            return True
        if headers.get("sec-fetch-site") == "cross-site":
            return False
        origin = headers.get("origin")
        return origin in (None, self._frontend_origin, f"http://{host}")
