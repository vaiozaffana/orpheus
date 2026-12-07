from asyncio import timeout
from contextvars import ContextVar
from urllib.parse import urlsplit

from repo_queue.handoff import Audience, ServiceScope, authenticate_service
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

internal_scope: ContextVar[ServiceScope] = ContextVar("production_service_scope")
LOOPBACK = ("localhost", "127.0.0.1", "::1")
MAX_INTERNAL_BODY = 256_000


class InternalEndpoint:
    def __init__(self, app: ASGIApp, secret: str, audience: Audience) -> None:
        self.app = app
        self.secret = secret
        self.audience = audience

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        try:
            host = urlsplit(f"//{request.headers.get('host', '')}").hostname
        except ValueError:
            host = None
        if (
            host not in LOOPBACK
            or request.client is None
            or request.client.host not in LOOPBACK
            or "origin" in request.headers
            or "x-forwarded-for" in request.headers
        ):
            await JSONResponse({"error": "forbidden"}, status_code=403)(scope, receive, send)
            return
        try:
            actor = authenticate_service(
                self.secret, self.audience, request.headers.get("authorization", "")
            )
        except ValueError:
            response = JSONResponse(
                {"error": "unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        received = bytearray()
        try:
            async with timeout(10):
                async for chunk in request.stream():
                    if len(received) + len(chunk) > MAX_INTERNAL_BODY:
                        await JSONResponse({"error": "payload_too_large"}, status_code=413)(
                            scope, receive, send
                        )
                        return
                    received.extend(chunk)
        except ClientDisconnect:
            return
        except TimeoutError:
            await JSONResponse({"error": "request_timeout"}, status_code=408)(scope, receive, send)
            return
        message: Message | None = {"type": "http.request", "body": bytes(received)}

        async def replay_body() -> Message:
            nonlocal message
            if message is not None:
                body, message = message, None
                return body
            return await receive()

        token = internal_scope.set(actor)
        try:
            await self.app(scope, replay_body, send)
        finally:
            internal_scope.reset(token)
