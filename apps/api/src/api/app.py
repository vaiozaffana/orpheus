from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from logging import getLogger
from typing import cast

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from repo_db import create_engine, create_session_factory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as DatabaseSession
from sqlalchemy.orm import sessionmaker
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response
from starlette.routing import Mount

from api.dependencies import DatabaseDependency
from api.modules.auth.router import router as auth_router
from api.modules.connections.router import router as connections_router
from api.modules.discovery.router import router as discovery_router
from api.modules.profile.router import router as profile_router
from api.modules.projects.assets import router as assets_router
from api.modules.projects.router import router as projects_router
from api.modules.runs.a2a import agent_mounts
from api.modules.runs.mcp import FixtureTools
from api.modules.runs.router import router as runs_router
from api.modules.users.router import router as users_router
from api.schemas import ApiHealthResponse
from api.settings import Settings

API_ERROR_CODES = {
    "unauthorized",
    "forbidden",
    "invalid_cursor",
    "user_not_found",
    "project_not_found",
    "asset_not_found",
    "run_not_found",
    "fixture_unavailable",
    "stale_preflight",
    "idempotency_conflict",
    "run_in_progress",
    "invalid_run_transition",
    "fixture_script_too_long",
}
logger = getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    session_factory: sessionmaker[DatabaseSession] | None = None,
) -> FastAPI:
    settings = settings or Settings()
    fixture_tools: FixtureTools | None = None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = None
        if session_factory is None:
            engine = create_engine(settings.database_url)
            app.state.session_factory = create_session_factory(engine)
        else:
            app.state.session_factory = session_factory
        try:
            if fixture_tools is None:
                yield
            else:
                async with fixture_tools.lifespan():
                    yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(title="Monorepo Template API", lifespan=lifespan)
    app.state.settings = settings
    secret = settings.internal_secret.get_secret_value()
    if (settings.node_env != "production" or settings.private_ai_enabled) and len(
        secret.encode()
    ) >= 32:

        def sessions() -> sessionmaker[DatabaseSession]:
            return cast(sessionmaker[DatabaseSession], app.state.session_factory)

        app.routes.extend(agent_mounts(sessions, settings.internal_url, secret))
        fixture_tools = FixtureTools(sessions, secret, settings)
        app.routes.append(Mount("/internal", app=fixture_tools.endpoint))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.client_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Idempotency-Key", "Last-Event-ID"],
    )

    @app.middleware("http")
    async def enforce_trusted_origin(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        origin = request.headers.get("origin")
        if (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and origin
            and origin not in settings.client_origins
        ):
            return JSONResponse({"error": "forbidden"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"error": "validation_error"}, status_code=400)

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException) -> JSONResponse:
        if isinstance(error.detail, str) and error.detail in API_ERROR_CODES:
            return JSONResponse({"error": error.detail}, status_code=error.status_code)
        return JSONResponse({"detail": error.detail}, status_code=error.status_code)

    @app.get("/health")
    @app.get("/health/live")
    def health() -> ApiHealthResponse:
        return ApiHealthResponse()

    @app.get("/health/ready")
    def ready(database: DatabaseDependency) -> ApiHealthResponse:
        try:
            database.execute(text("SELECT 1"))
        except SQLAlchemyError:
            logger.warning("API database readiness check failed")
            raise HTTPException(status_code=503, detail="Database unavailable.") from None
        return ApiHealthResponse()

    app.include_router(auth_router)
    app.include_router(connections_router)
    app.include_router(discovery_router)
    app.include_router(profile_router)
    app.include_router(projects_router)
    app.include_router(assets_router)
    app.include_router(runs_router)
    app.include_router(users_router)
    return app
