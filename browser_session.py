"""Reload-safe, process-local browser sessions and origin checks."""

from dataclasses import dataclass
import os
import secrets
import time
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse

LOCAL_ORIGINS = ("http://127.0.0.1:8080", "http://localhost:8080")
SESSION_SECONDS = 12 * 60 * 60


@dataclass(frozen=True)
class Credential:
    token: str
    expires_at: int


class BrowserSessions:
    """The signed browser cookie contains an ID. Tokens stay in this registry."""

    def __init__(self, limit=1024):
        self.entries: dict[str, Credential] = {}
        self.limit = limit

    def get(self, session_id):
        entry = self.entries.get(session_id)
        if entry and entry.expires_at <= time.time():
            self.entries.pop(session_id, None)
            return None
        return entry.token if entry else None

    def put(self, session_id, token, expires_at):
        now = time.time()
        for key, entry in list(self.entries.items()):
            if entry.expires_at <= now:
                self.entries.pop(key)
        if session_id not in self.entries and len(self.entries) >= self.limit:
            oldest = next(iter(self.entries))
            self.entries.pop(oldest)
        self.entries[session_id] = Credential(token, expires_at)

    def forget(self, session_id, token):
        if self.get(session_id) == token:
            self.entries.pop(session_id, None)


SESSIONS = BrowserSessions()


def browser_settings(*, port=8080):
    origin = os.environ.get("ALTRAIL_PUBLIC_ORIGIN", "").rstrip("/")
    secret = os.environ.get("ALTRAIL_SESSION_SECRET")
    if origin:
        parts = urlsplit(origin)
        if (parts.scheme != "https" or not parts.hostname or parts.path or parts.query
                or parts.fragment or parts.username or parts.password):
            raise ValueError("ALTRAIL_PUBLIC_ORIGIN must be an HTTPS origin without a path or credentials.")
        if not secret or len(secret) < 32:
            raise ValueError("HTTPS mode requires an ALTRAIL_SESSION_SECRET of at least 32 characters.")
    loopback = LOCAL_ORIGINS if port == 8080 else (f"http://127.0.0.1:{port}", f"http://localhost:{port}")
    cookie_name = "altrail_session" if port == 8080 else f"altrail_session_{port}"
    return (origin,) if origin else loopback, secret or secrets.token_urlsafe(32), {
        "session_cookie": f"__Host-{cookie_name}" if origin else cookie_name,
        "same_site": "strict",
        "https_only": bool(origin),
        "max_age": SESSION_SECONDS,
    }


class SameOrigin:
    """Restrict browser mutations and Socket.IO handshakes to trusted origins."""

    def __init__(self, app, origins):
        self.app = app
        self.origins = frozenset(origins)

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind in ("http", "websocket"):
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            socket_request = kind == "websocket" or scope["path"].startswith("/_nicegui_ws/")
            unsafe = scope.get("method", "GET") not in ("GET", "HEAD", "OPTIONS")
            same_site = headers.get("sec-fetch-site")
            verified = origin in self.origins if origin is not None else same_site == "same-origin"
            if (socket_request or unsafe) and not verified:
                if kind == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    await PlainTextResponse("Origin not permitted.", status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
