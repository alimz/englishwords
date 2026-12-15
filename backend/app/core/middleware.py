import logging
import time
from typing import cast
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.errors import AppError, internal_error, problem

logger = logging.getLogger(__name__)
CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
MUTATION_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class RequestMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        start = time.perf_counter()
        status = 500
        started = False
        path = scope["path"]
        method = scope["method"]

        async def send_with_headers(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                status = message["status"]
                started = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                headers.setdefault("Content-Security-Policy", CSP)
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        try:
            if method in MUTATION_METHODS:
                await self._mutation(scope, receive, send_with_headers)
            else:
                await self.app(scope, receive, send_with_headers)
        except Exception as error:
            if started:
                raise
            await internal_error(Request(scope), error)(scope, receive, send_with_headers)
        finally:
            route = scope.get("route")
            safe_path = getattr(route, "path", None) or (path if path == "/" else "<unmatched>")
            logger.info(
                "request_completed",
                extra={
                    "request_id": request_id,
                    "method": method,
                    "path": safe_path,
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                },
            )

    async def _mutation(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = Headers(scope=scope)
        if headers.get("origin") not in self.settings.allowed_origins:
            await problem(
                Request(scope), AppError(403, "invalid_origin", "Browser origin is not allowed.")
            )(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = cast(bytes, message.get("body", b""))
            if len(body) + len(chunk) > self.settings.request_max_bytes:
                await problem(
                    Request(scope),
                    AppError(413, "body_too_large", "The request body is too large."),
                )(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break
        if (
            body
            and headers.get("content-type", "").split(";", 1)[0].strip().lower()
            != "application/json"
        ):
            await problem(Request(scope), AppError(415, "content_type", "Send the body as JSON."))(
                scope, receive, send
            )
            return

        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
