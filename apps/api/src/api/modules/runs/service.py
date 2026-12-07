import json
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from repo_ai.config import AiError, cipher
from repo_ai.gateway import approved_base
from repo_ai.production import LivePlan
from repo_db.models import (
    Connection,
    HarnessRegistration,
    NarrationAsset,
    PlanningModelRegistration,
    PreflightPlan,
    ProductionRun,
    Project,
    RenderAsset,
    RunDispatch,
    User,
    utc_now,
)
from repo_db.production import ACTIVE_STATUSES, append_event, finish_run
from repo_queue.fixture import plan_scenes
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from api.modules.projects.service import latest_script, owned_projects
from api.modules.runs.schemas import PreflightInput, RunResponse
from api.settings import Settings


class RunConflict(Exception):
    pass


def owned_runs(owner_id: str) -> Select[ProductionRun]:
    return select(ProductionRun).where(
        ProductionRun.owner_id == owner_id,
        ProductionRun.project_id.in_(owned_projects(owner_id).with_only_columns(Project.id)),
    )


def freeze(project: Project) -> dict[str, object]:
    return {
        "template": project.template,
        "language": project.language,
        "duration_seconds": project.duration_seconds,
        "narration": "captions_only",
        "payment_source": "demo",
    }


def read_live_plan(plan: PreflightPlan) -> LivePlan | None:
    value = plan.settings.get("live")
    return LivePlan.model_validate(value) if value is not None else None


def live_plan(
    database: Session, settings: Settings, owner: str, body: PreflightInput
) -> LivePlan | None:
    if body.planning_connection_id is None and body.execution_connection_id is None:
        return None
    if not settings.permits_live(owner):
        raise RunConflict("live_unavailable")
    if not body.planning_connection_id or not body.execution_connection_id:
        raise RunConflict("live_bindings_required")
    if body.budget_limit_usd is not None:
        raise RunConflict("planning_price_unknown")
    if not body.acknowledge_provider_usage:
        raise RunConflict("provider_usage_approval_required")
    planner = database.get(Connection, body.planning_connection_id)
    executor = database.get(Connection, body.execution_connection_id)
    if (
        planner is None
        or executor is None
        or planner.owner_id != owner
        or executor.owner_id != owner
    ):
        raise RunConflict("live_bindings_required")
    limits = LivePlan(
        planning_connection_id=planner.id,
        planning_revision=planner.revision,
        execution_connection_id=executor.id,
        execution_revision=executor.revision,
        max_planning_tokens=body.max_planning_tokens,
        max_harness_calls=body.max_harness_calls,
        max_harness_seconds=body.max_harness_seconds,
    )
    if limits.max_harness_seconds // limits.max_harness_calls < 10:
        raise RunConflict("codex_budget_exhausted")
    validate_live(database, settings, owner, limits)
    return limits


def validate_live(database: Session, settings: Settings, owner: str, limits: LivePlan) -> None:
    if not settings.permits_live(owner):
        raise RunConflict("live_unavailable")
    planner = database.get(Connection, limits.planning_connection_id)
    executor = database.get(Connection, limits.execution_connection_id)
    if (
        planner is None
        or executor is None
        or planner.owner_id != owner
        or executor.owner_id != owner
        or planner.revision != limits.planning_revision
        or executor.revision != limits.execution_revision
        or planner.provider != "openai_compatible"
        or executor.provider != "codex"
    ):
        raise RunConflict("stale_preflight")
    registration = database.get(PlanningModelRegistration, planner.id)
    if registration is None or registration.revision != planner.revision or not planner.base_url:
        raise RunConflict("planning_credentials_unavailable")
    try:
        approved_base(settings, planner.base_url)
        cipher(settings)
    except AiError as error:
        raise RunConflict(str(error)) from None
    harness = database.get(HarnessRegistration, executor.id)
    if (
        harness is None
        or not settings.codex_socket
        or not settings.codex_binding
        or executor.runtime_binding != settings.codex_binding
    ):
        raise RunConflict("codex_binding_unavailable")
    if harness.status != "ready":
        raise RunConflict(
            "codex_auth_required" if harness.status == "configured" else harness.status
        )


def validate_narration(database: Session, project: Project, asset_id: UUID) -> NarrationAsset:
    audio = database.get(NarrationAsset, asset_id)
    if audio is None or audio.project_id != project.id:
        raise RunConflict("narration_unavailable")
    if audio.language != project.language:
        raise RunConflict("narration_language_mismatch")
    if abs(audio.duration_frames - project.duration_seconds * 30) > 4:
        raise RunConflict("narration_timing_mismatch")
    return audio


def preflight(
    database: Session, project: Project, body: PreflightInput, runtime: Settings
) -> PreflightPlan:
    revision_id = body.script_revision_id
    script = latest_script(database, project.id)
    if script is None or script.id != revision_id:
        raise RunConflict("stale_preflight")
    if body.animation_mode != "motion_graphics":
        raise RunConflict("unsupported_animation_mode")
    limits = live_plan(database, runtime, project.owner_id, body)
    try:
        if limits is None:
            plan_scenes(script.content, project.duration_seconds * 30)
    except ValueError:
        raise RunConflict("fixture_script_too_long") from None
    settings = freeze(project)
    if limits is not None:
        settings["live"] = limits.model_dump(mode="json")
        settings["payment_source"] = "byok_and_codex_subscription"
    if body.narration_asset_id:
        audio = validate_narration(database, project, body.narration_asset_id)
        settings.update(narration="uploaded", narration_asset_id=str(audio.id))
    plan = PreflightPlan(
        project_id=project.id,
        script_revision_id=revision_id,
        settings=settings,
        request_hash=sha256(
            json.dumps([str(project.id), str(revision_id), settings], sort_keys=True).encode()
        ).hexdigest(),
        expires_at=utc_now() + timedelta(minutes=15),
    )
    database.add(plan)
    database.commit()
    return plan


def start_run(
    database: Session,
    project_id: UUID,
    owner_id: str,
    plan_id: UUID,
    key: str,
    runtime: Settings,
) -> ProductionRun:
    # Owner-scoped keys can collide across projects. Acquire their common lock first.
    database.get(User, owner_id, with_for_update=True)
    previous = database.scalar(
        select(ProductionRun).where(
            ProductionRun.owner_id == owner_id, ProductionRun.idempotency_key == key
        )
    )
    if previous is not None:
        if previous.project_id != project_id or previous.plan_id != plan_id:
            raise RunConflict("idempotency_conflict")
        return previous
    project = database.scalar(
        owned_projects(owner_id)
        .where(Project.id == project_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if project is None:
        raise RunConflict("project_not_found")
    plan = database.get(PreflightPlan, plan_id)
    script = latest_script(database, project_id)
    if (
        plan is None
        or plan.project_id != project_id
        or plan.expires_at <= utc_now()
        or script is None
        or plan.script_revision_id != script.id
        or any(
            plan.settings.get(field) != getattr(project, field)
            for field in ("template", "language", "duration_seconds")
        )
    ):
        raise RunConflict("stale_preflight")
    if database.scalar(
        select(ProductionRun.id)
        .where(ProductionRun.project_id == project_id, ProductionRun.status.in_(ACTIVE_STATUSES))
        .limit(1)
    ):
        raise RunConflict("run_in_progress")

    narration_id = plan.settings.get("narration_asset_id")
    if isinstance(narration_id, str):
        validate_narration(database, project, UUID(narration_id))
    limits = read_live_plan(plan)
    if limits is not None:
        validate_live(database, runtime, owner_id, limits)
        if database.scalar(
            select(ProductionRun.id)
            .where(
                ProductionRun.owner_id == owner_id,
                ProductionRun.graph_version == "live-v1",
                ProductionRun.status.in_(("queued", "running", "cancelling")),
            )
            .limit(1)
        ):
            raise RunConflict("live_run_in_progress")

    run = ProductionRun(
        graph_version="live-v1" if limits else "fixture-v1",
        project_id=project_id,
        owner_id=owner_id,
        idempotency_key=key,
        plan_id=plan_id,
        deadline_at=utc_now() + timedelta(minutes=20),
    )
    database.add(run)
    database.flush()
    database.add(RunDispatch(run_id=run.id, dedupe_key=f"run:{run.id}"))
    append_event(database, run, "run.status", status=run.status, progress=run.progress)
    database.commit()
    return run


def run_response(database: Session, run: ProductionRun) -> RunResponse:
    asset_id = database.scalar(select(RenderAsset.id).where(RenderAsset.run_id == run.id))
    return RunResponse.model_validate(
        {
            "run_id": run.id,
            "project_id": run.project_id,
            "status": run.status,
            "stage": run.stage,
            "progress": run.progress,
            "last_event_seq": run.last_event_seq,
            "asset_id": asset_id,
            "error_code": run.error_code,
            "can_resume": (
                run.status == "needs_action"
                and run.graph_version != "live-v1"
                and not run.cancel_requested
                and run.recovery_count < 2
                and run.deadline_at > utc_now()
            ),
        }
    )


def cancel_run(database: Session, run: ProductionRun) -> None:
    if run.cancel_requested:
        return
    if run.status not in ACTIVE_STATUSES:
        raise RunConflict("invalid_run_transition")
    run.cancel_requested = True
    if run.status == "running":
        run.status = "cancelling"
        append_event(database, run, "run.status", status=run.status, progress=run.progress)
    else:
        finish_run(database, run, "cancelled")
    database.commit()


def resume_run(database: Session, run: ProductionRun) -> None:
    dispatch = database.get(RunDispatch, f"run:{run.id}")
    if (
        run.status != "needs_action"
        or run.graph_version == "live-v1"
        or run.cancel_requested
        or run.recovery_count >= 2
        or run.deadline_at <= utc_now()
        or dispatch is None
    ):
        raise RunConflict("invalid_run_transition")
    run.status = "queued"
    run.recovery_count += 1
    run.consecutive_failures = 0
    run.error_code = None
    dispatch.state = "pending"
    dispatch.available_at = utc_now()
    append_event(database, run, "run.status", status=run.status, progress=run.progress)
    database.commit()
