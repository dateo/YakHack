"""
The web app served by the API itself: one process, one port (standalone mode).

The built web app (web/dist, `npm run build`) calls the API under /api, as it does
behind the Vite dev server and a reverse proxy. WebUi wraps the API's ASGI app:

- /api/... goes to the API with the prefix removed;
- a file that exists in web/dist (scripts, styles, images) is served from there;
- a browser page load (GET or HEAD that accepts text/html) of any other path gets
  index.html, so /analysis/p123 opens the app on that page;
- everything else (JSON clients calling /health, /podcasts, the e2e tests, /docs)
  goes to the API unchanged.

Without web/dist, or with YAKHACK_SERVE_WEB=off, the API runs alone as before.
"""

from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

Scope = Dict[str, Any]
ASGIApp = Callable[[Scope, Callable, Callable], Awaitable[None]]

API_PREFIX = "/api"
API_ONLY = ("/docs", "/redoc", "/openapi.json")  # HTML pages of the API itself
DEFAULT_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


def web_dist(env: Optional[Dict[str, str]] = None) -> Optional[Path]:
    """The built web app to serve, or None (not built, or switched off)."""
    env = os.environ if env is None else env
    if (env.get("YAKHACK_SERVE_WEB") or "on").strip().lower() in ("off", "0", "false", "no"):
        return None
    dist = Path(env.get("YAKHACK_WEB_DIST") or DEFAULT_DIST)
    return dist if (dist / "index.html").is_file() else None


def _accepts_html(scope: Scope) -> bool:
    for name, value in scope.get("headers") or []:
        if name == b"accept":
            return b"text/html" in value
    return False


class WebUi:
    def __init__(self, api: ASGIApp, dist: Path) -> None:
        self.api = api
        self.dist = dist.resolve()

    def _file(self, path: str) -> Optional[Path]:
        """A file of the build for this URL path; never outside the build folder."""
        relative = path.lstrip("/")
        if not relative:
            return None
        candidate = (self.dist / relative).resolve()
        if self.dist not in candidate.parents or not candidate.is_file():
            return None
        return candidate

    async def __call__(self, scope: Scope, receive: Callable, send: Callable) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.api(scope, receive, send)
            return
        path = scope.get("path") or "/"
        if path == API_PREFIX or path.startswith(API_PREFIX + "/"):
            stripped = path[len(API_PREFIX):] or "/"
            raw = scope.get("raw_path")
            inner = {**scope, "path": stripped,
                     "raw_path": raw[len(API_PREFIX):] if isinstance(raw, bytes) and raw.startswith(b"/api") else raw}
            await self.api(inner, receive, send)
            return
        if scope["type"] == "http" and scope.get("method") in ("GET", "HEAD") and not path.startswith(API_ONLY):
            found = self._file(path)
            if found is None and _accepts_html(scope):
                found = self.dist / "index.html"
            if found is not None:
                await self._send_file(scope, send, found)
                return
        await self.api(scope, receive, send)

    async def _send_file(self, scope: Scope, send: Callable, file: Path) -> None:
        body = file.read_bytes()
        content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type += "; charset=utf-8"
        # hashed build assets never change; index.html must always be fresh
        cache = b"public, max-age=31536000, immutable" if "/assets/" in str(file) else b"no-cache"
        await send({"type": "http.response.start", "status": 200, "headers": [
            (b"content-type", content_type.encode()), (b"content-length", str(len(body)).encode()),
            (b"cache-control", cache)]})
        await send({"type": "http.response.body", "body": b"" if scope.get("method") == "HEAD" else body})


def with_web_ui(api: ASGIApp, env: Optional[Dict[str, str]] = None) -> ASGIApp:
    dist = web_dist(env)
    return WebUi(api, dist) if dist else api
