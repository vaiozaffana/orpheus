import json
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from repo_db.models import (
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
from api.modules.runs.schemas import RunResponse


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


def preflight(database: Session, project: Project, revision_id: UUID) -> PreflightPlan:
    script = latest_script(database, project.id)
    if script is None or script.id != revision_id:
        raise RunConflict("stale_preflight")
    try:
        plan_scenes(script.content, project.duration_seconds * 30)
    except ValueError:
        raise RunConflict("fixture_script_too_long") from None
    settings = freeze(project)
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
    database: Session, project_id: UUID, owner_id: str, plan_id: UUID, key: str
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
        or plan.settings != freeze(project)
    ):
        raise RunConflict("stale_preflight")
    if database.scalar(
        select(ProductionRun.id)
        .where(ProductionRun.project_id == project_id, ProductionRun.status.in_(ACTIVE_STATUSES))
        .limit(1)
    ):
        raise RunConflict("run_in_progress")

    run = ProductionRun(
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
