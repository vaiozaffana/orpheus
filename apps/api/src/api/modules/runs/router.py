from asyncio import sleep, to_thread
from collections.abc import AsyncIterator
from pathlib import Path
from time import monotonic
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from repo_db.models import ProductionRun, RunEvent, User, utc_now
from repo_db.models import Session as AccountSession
from repo_db.production import TERMINAL_STATUSES, events_after
from sqlalchemy.orm import Session, sessionmaker

from api.dependencies import CurrentAuthDependency, DatabaseDependency
from api.modules.auth.service import is_user_banned
from api.modules.connections.router import get_settings
from api.modules.projects.router import ProjectDependency
from api.modules.projects.schemas import Language
from api.modules.runs import service
from api.modules.runs.narration import NarrationResponse, upload_narration
from api.modules.runs.schemas import (
    PreflightInput,
    PreflightResponse,
    RunAccepted,
    RunEventResponse,
    RunResponse,
    StartRun,
)

router = APIRouter(tags=["runs"])


def require_production(request: Request) -> None:
    settings = get_settings(request)
    if settings.node_env == "test":
        return
    if (
        not settings.production_enabled
        or settings.storage_backend != "fixture"
        or not Path(settings.storage_fixture_dir).is_absolute()
        or len(settings.internal_secret.get_secret_value().encode()) < 32
    ):
        raise HTTPException(status_code=503, detail="fixture_unavailable")


def conflict(error: service.RunConflict) -> HTTPException:
    code = str(error)
    return HTTPException(404 if code == "project_not_found" else 409, detail=code)


@router.post("/projects/{project_id}/narration", status_code=201)
async def add_narration(
    language: Language,
    project: ProjectDependency,
    database: DatabaseDependency,
    request: Request,
) -> NarrationResponse:
    require_production(request)
    if language != project.language:
        raise HTTPException(409, detail="narration_language_mismatch")
    directory = get_settings(request).storage_fixture_dir
    if not Path(directory).is_absolute() or not Path(directory).is_dir():
        raise HTTPException(503, detail="narration_storage_unavailable")
    return await upload_narration(request, database, project.id, language, directory)


@router.post("/projects/{project_id}/preflight", status_code=201)
def preflight(
    body: PreflightInput, project: ProjectDependency, database: DatabaseDependency, request: Request
) -> PreflightResponse:
    require_production(request)
    try:
        plan = service.preflight(database, project, body, get_settings(request))
    except service.RunConflict as error:
        raise conflict(error) from None
    limit = service.read_live_plan(plan)
    return PreflightResponse(
        plan_id=plan.id,
        expires_at=plan.expires_at,
        payment_source="byok_and_codex_subscription" if limit else "demo",
        estimate_usd=None if limit else {"min": "0.00", "max": "0.00"},
        narration="uploaded" if "narration_asset_id" in plan.settings else "captions_only",
        max_planning_tokens=limit.max_planning_tokens if limit else None,
        max_harness_calls=limit.max_harness_calls if limit else None,
        max_harness_seconds=limit.max_harness_seconds if limit else None,
        warnings=[
            "Planner cost and remaining Codex subscription usage are unknown.",
            "Provider usage can continue after a timeout or cancellation.",
        ]
        if limit
        else [],
    )


@router.post("/projects/{project_id}/runs", status_code=202)
def start_run(
    body: StartRun,
    project: ProjectDependency,
    database: DatabaseDependency,
    auth: CurrentAuthDependency,
    request: Request,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")
    ],
) -> RunAccepted:
    require_production(request)
    try:
        run = service.start_run(
            database, project.id, auth.user.id, body.plan_id, key, get_settings(request)
        )
    except service.RunConflict as error:
        raise conflict(error) from None
    return RunAccepted.model_validate({"run_id": run.id, "status": run.status})


def get_run(database: Session, run_id: UUID, owner_id: str, *, lock: bool = False) -> ProductionRun:
    query = service.owned_runs(owner_id).where(ProductionRun.id == run_id)
    if lock:
        query = query.with_for_update()
    run = database.scalar(query)
    if run is None:
        raise HTTPException(status_code=404, detail="run_not_found")
    return run


@router.get("/runs/{run_id}")
def read_run(
    run_id: UUID, database: DatabaseDependency, auth: CurrentAuthDependency
) -> RunResponse:
    return service.run_response(database, get_run(database, run_id, auth.user.id))


@router.get("/projects/{project_id}/runs/latest")
def latest_run(
    project: ProjectDependency, database: DatabaseDependency, auth: CurrentAuthDependency
) -> RunResponse | None:
    run = database.scalar(
        service.owned_runs(auth.user.id)
        .where(ProductionRun.project_id == project.id)
        .order_by(ProductionRun.created_at.desc(), ProductionRun.id.desc())
        .limit(1)
    )
    return service.run_response(database, run) if run is not None else None


@router.post("/runs/{run_id}/cancel", status_code=202)
def cancel(run_id: UUID, database: DatabaseDependency, auth: CurrentAuthDependency) -> RunResponse:
    run = get_run(database, run_id, auth.user.id, lock=True)
    try:
        service.cancel_run(database, run)
    except service.RunConflict as error:
        raise conflict(error) from None
    return service.run_response(database, run)


@router.post("/runs/{run_id}/resume", status_code=202)
def resume(
    run_id: UUID, database: DatabaseDependency, auth: CurrentAuthDependency, request: Request
) -> RunResponse:
    require_production(request)
    database.get(User, auth.user.id, with_for_update=True)
    run = get_run(database, run_id, auth.user.id, lock=True)
    try:
        service.resume_run(database, run)
    except service.RunConflict as error:
        raise conflict(error) from None
    return service.run_response(database, run)


def event_page(
    factory: sessionmaker[Session], run_id: UUID, owner_id: str, session_id: str, cursor: int
) -> tuple[list[RunEvent], bool]:
    with factory() as database:
        account_session = database.get(AccountSession, session_id)
        user = database.get(User, owner_id)
        now = utc_now()
        if (
            account_session is None
            or account_session.user_id != owner_id
            or account_session.expires_at <= now
            or user is None
            or is_user_banned(user, now)
        ):
            return [], True
        run = database.scalar(service.owned_runs(owner_id).where(ProductionRun.id == run_id))
        if run is None:
            return [], True
        batch = events_after(database, run_id, cursor)
        return batch, run.status in TERMINAL_STATUSES and len(batch) < 100


@router.get("/runs/{run_id}/events")
def stream_events(
    run_id: UUID,
    database: DatabaseDependency,
    auth: CurrentAuthDependency,
    request: Request,
    last_event_id: Annotated[int | None, Header(ge=0, le=2**31 - 1)] = None,
    after: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
) -> StreamingResponse:
    owner_id = auth.user.id
    session_id = auth.session.id
    get_run(database, run_id, owner_id)
    database.rollback()
    factory = cast(sessionmaker[Session], request.app.state.session_factory)

    async def stream() -> AsyncIterator[str]:
        cursor = last_event_id if last_event_id is not None else after
        deadline = monotonic() + 60
        heartbeat = 0.0
        while monotonic() < deadline and not await request.is_disconnected():
            batch, done = await to_thread(event_page, factory, run_id, owner_id, session_id, cursor)
            for event in batch:
                model = RunEventResponse.model_validate(event, from_attributes=True)
                cursor = model.seq
                data = model.model_dump_json(by_alias=True)
                yield f"id: {cursor}\nevent: {model.type}\ndata: {data}\n\n"
            if done:
                return
            if len(batch) < 100:
                if monotonic() >= heartbeat:
                    yield ": heartbeat\n\n"
                    heartbeat = monotonic() + 15
                await sleep(0.5)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
