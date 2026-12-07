import json
from asyncio import timeout
from hashlib import sha256
from logging import getLogger
from time import monotonic
from uuid import uuid4

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from api.settings import Settings

logger = getLogger(__name__)
HEALTH_PATHS = {"/health", "/health/live", "/health/ready"}
AUTH_PATHS = {"/api/auth/sign-in/email", "/api/auth/sign-up/email"}


class RequestControls:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.redis = (
            None
            if settings.node_env == "test"
            else Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
        )

    async def check_rate(self, request: Request) -> Response | None:
        path = request.scope["path"].rstrip("/")
        if self.redis is None or request.method == "OPTIONS" or path in HEALTH_PATHS:
            return None
        if path == "/internal" or path.startswith("/internal/"):
            return None
        strict = request.method == "POST" and path in AUTH_PATHS
        maximum, window = (10, 900) if strict else (240, 60)
        peer = request.client.host if request.client else "unknown"
        key = "orpheus:rate:" + ("auth:" if strict else "api:") + sha256(peer.encode()).hexdigest()
        try:
            async with timeout(2), self.redis.pipeline() as transaction:
                transaction.execute_command("SET", key, "0", "EX", window, "NX")
                transaction.execute_command("INCR", key)
                transaction.execute_command("TTL", key)
                response = await transaction.execute()
        except (RedisError, TimeoutError):
            return JSONResponse({"error": "request_limit_unavailable"}, status_code=503)
        _, count, ttl = response
        if count > maximum:
            return JSONResponse(
                {"error": "rate_limited"},
                status_code=429,
                headers={"Retry-After": str(max(1, ttl))},
            )
        return None

    async def handle(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = uuid4().hex
        started = monotonic()
        status = 500
        response: Response
        try:
            origin = request.headers.get("origin")
            unsafe = request.method not in {"GET", "HEAD", "OPTIONS"}
            if unsafe and (
                (origin is not None and origin not in self.settings.client_origins)
                or (origin is None and request.headers.get("sec-fetch-site") == "cross-site")
            ):
                response = JSONResponse({"error": "forbidden"}, status_code=403)
            else:
                response = await self.check_rate(request) or await call_next(request)
            response.headers["X-Request-ID"] = request_id
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("Cache-Control", "no-store")
            status = response.status_code
            return response
        finally:
            if request.scope["path"] not in HEALTH_PATHS or status >= 400:
                route = request.scope.get("route")
                logger.info(
                    "%s",
                    json.dumps(
                        {
                            "event": "http.request",
                            "request_id": request_id,
                            "route": getattr(route, "path", "unmatched"),
                            "status": status,
                            "elapsed_ms": round((monotonic() - started) * 1000),
                        }
                    ),
                )
