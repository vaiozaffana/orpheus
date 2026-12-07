"""Transactional run state shared by the HTTP and worker entry points."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from repo_db.models import (
    AgentTask,
    ProductionRun,
    Project,
    RunDispatch,
    RunEvent,
    RunJob,
    UsageLedger,
    utc_now,
)

TERMINAL_STATUSES = ("succeeded", "failed", "cancelled")
ACTIVE_STATUSES = ("queued", "running", "cancelling", "needs_action")
LEASE_DURATION = timedelta(seconds=30)


class RunStopped(Exception):
    """The caller has lost its fence or the run is no longer eligible to advance."""


def lock_run(database: Session, run_id: UUID) -> ProductionRun | None:
    return database.get(ProductionRun, run_id, with_for_update=True, populate_existing=True)


def append_event(database: Session, run: ProductionRun, kind: str, **payload: object) -> None:
    # The caller holds the run row lock or is inserting the run in this transaction.
    run.last_event_seq += 1
    database.add(RunEvent(run_id=run.id, seq=run.last_event_seq, type=kind, payload=payload))


def events_after(database: Session, run_id: UUID, cursor: int) -> list[RunEvent]:
    return list(
        database.scalars(
            select(RunEvent)
            .where(RunEvent.run_id == run_id, RunEvent.seq > cursor)
            .order_by(RunEvent.seq)
            .limit(100)
        )
    )


def finish_run(
    database: Session, run: ProductionRun, status: str, error_code: str | None = None
) -> None:
    event = {
        "succeeded": "run.completed",
        "failed": "run.failed",
        "cancelled": "run.cancelled",
        "needs_action": "run.needs_action",
    }[status]
    run.status = status
    run.error_code = error_code
    run.lease_expires_at = None
    if status == "succeeded":
        run.progress = 100
    else:
        database.execute(
            update(AgentTask)
            .where(AgentTask.run_id == run.id, AgentTask.status.in_(("submitted", "working")))
            .values(status="canceled", lease_expires_at=None)
        )
        open_jobs = select(RunJob.operation_key).where(
            RunJob.run_id == run.id, RunJob.status.in_(("queued", "running"))
        )
        database.execute(
            update(UsageLedger)
            .where(
                UsageLedger.operation_key.in_(open_jobs),
                UsageLedger.status == "reserved",
            )
            .values(status="released", released_microusd=UsageLedger.reserved_microusd)
        )
        database.execute(
            update(UsageLedger)
            .where(UsageLedger.operation_key.in_(open_jobs), UsageLedger.status == "invoking")
            .values(status="outcome_unknown")
        )
        database.execute(
            update(RunJob)
            .where(RunJob.run_id == run.id, RunJob.status.in_(("queued", "running")))
            .values(status="cancelled" if status == "cancelled" else "failed")
        )
    database.execute(update(RunDispatch).where(RunDispatch.run_id == run.id).values(state="closed"))
    append_event(
        database, run, event, status=run.status, progress=run.progress, errorCode=error_code
    )


def claim_run(database: Session, run_id: UUID) -> int | None:
    run = lock_run(database, run_id)
    now = utc_now()
    if (
        run is None
        or run.status not in ("queued", "running", "cancelling")
        or (run.lease_expires_at is not None and run.lease_expires_at > now)
    ):
        return None
    project = database.get(Project, run.project_id)
    if run.cancel_requested or project is None or project.deleted_at is not None:
        finish_run(database, run, "cancelled")
        return None
    if run.deadline_at <= now or run.graph_version not in ("fixture-v1", "live-v1"):
        code = "run_deadline" if run.deadline_at <= now else "unsupported_graph_version"
        finish_run(database, run, "failed", code)
        return None
    run.fence += 1
    run.lease_expires_at = now + LEASE_DURATION
    if run.status == "queued":
        run.status = "running"
        append_event(database, run, "run.status", status=run.status, progress=run.progress)
    return run.fence


def require_running(database: Session, run_id: UUID, fence: int) -> ProductionRun:
    run = lock_run(database, run_id)
    now = utc_now()
    if (
        run is None
        or run.fence != fence
        or run.status != "running"
        or run.cancel_requested
        or run.deadline_at <= now
        or run.lease_expires_at is None
        or run.lease_expires_at <= now
    ):
        raise RunStopped
    project = database.get(Project, run.project_id)
    if project is None or project.deleted_at is not None:
        raise RunStopped
    run.lease_expires_at = now + LEASE_DURATION
    return run
