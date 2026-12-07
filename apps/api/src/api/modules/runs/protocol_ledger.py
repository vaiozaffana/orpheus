import json
from datetime import UTC
from hashlib import sha256
from uuid import UUID, uuid5

from repo_db.models import (
    AgentInbox,
    AgentTask,
    PreflightPlan,
    ProductionRun,
    ProductionScene,
    Project,
    RunDispatch,
    RunJob,
    UsageLedger,
)
from repo_db.production import lock_run, require_running
from repo_queue.handoff import Handoff, ServiceScope, Skill
from sqlalchemy import select
from sqlalchemy.orm import Session

AGENT_TERMINAL = ("completed", "failed", "canceled")


class HandoffRejected(ValueError):
    pass


def hash_value(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(data.encode()).hexdigest()


def graph_scope(database: Session, scope: ServiceScope, *, mutate: bool = True) -> ProductionRun:
    run = lock_run(database, scope.run_id) if mutate else database.get(ProductionRun, scope.run_id)
    if (
        run is None
        or scope.role != "graph"
        or scope.agent_task_id is not None
        or scope.sub != run.owner_id
        or (mutate and scope.fence != run.fence)
    ):
        raise HandoffRejected
    project = database.get(Project, run.project_id)
    if project is None or project.deleted_at is not None:
        raise HandoffRejected
    return run


def accept(
    database: Session, scope: ServiceScope, skill: Skill, message_id: UUID, request: Handoff
) -> AgentTask:
    run = graph_scope(database, scope)
    if (
        request.project_id != run.project_id
        or request.run_id != run.id
        or request.plan_revision_id != run.plan_id
        or request.skill != skill
        or request.deadline_at > run.deadline_at.replace(tzinfo=UTC)
    ):
        raise HandoffRejected
    payload = request.model_dump(mode="json")
    digest = hash_value(payload)
    sender = f"graph:{run.owner_id}"
    inbox = database.get(AgentInbox, (sender, message_id))
    if inbox is not None:
        task = database.get(AgentTask, inbox.task_id)
        if task is None or task.run_id != run.id or digest != inbox.payload_hash:
            raise HandoffRejected
        return task

    require_running(database, run.id, scope.fence)
    job = database.get(RunJob, request.operation_id)
    reservation = database.get(UsageLedger, request.budget_reservation_id)
    plan = database.get(PreflightPlan, run.plan_id)
    live = run.graph_version == "live-v1"
    provider = ("openai_compatible" if skill == "plan_scenes" else "codex") if live else "fixture"
    if (
        job is None
        or job.run_id != run.id
        or job.kind != skill
        or job.scene_id != request.scene_id
        or job.operation_key != request.budget_reservation_id
        or reservation is None
        or reservation.status != "reserved"
        or reservation.provider != provider
        or request.constraints != ("live-v1" if live else "captions-only-fixture-v1")
        or plan is None
        or request.input_artifact_ids != [plan.script_revision_id]
    ):
        raise HandoffRejected
    if skill == "implement_scene":
        scene = database.get(ProductionScene, request.scene_id) if request.scene_id else None
        if (
            scene is None
            or scene.run_id != run.id
            or scene.revision != request.scene_revision
            or request.expected_output_schema != "uss-scene-v1"
        ):
            raise HandoffRejected
    elif request.scene_revision is not None or request.expected_output_schema != (
        "live-storyboard-v1" if run.graph_version == "live-v1" else "fixture-storyboard-v1"
    ):
        raise HandoffRejected

    task = database.scalar(
        select(AgentTask).where(
            AgentTask.owner_id == run.owner_id, AgentTask.operation_id == request.operation_id
        )
    )
    if task is None:
        task = AgentTask(
            owner_id=run.owner_id,
            run_id=run.id,
            operation_id=request.operation_id,
            message_id=message_id,
            context_id=uuid5(run.id, skill),
            skill=skill,
            request=payload,
            input_hash=digest,
            deadline_at=request.deadline_at.astimezone(UTC).replace(tzinfo=None),
        )
        database.add(task)
        database.flush()
        database.add(
            RunDispatch(run_id=run.id, agent_task_id=task.id, dedupe_key=f"agent:{task.id}")
        )
    elif task.run_id != run.id or digest != task.input_hash:
        raise HandoffRejected
    database.add(
        AgentInbox(sender=sender, message_id=message_id, payload_hash=digest, task_id=task.id)
    )
    return task


def find_task(
    database: Session, scope: ServiceScope, skill: Skill, task_id: UUID, *, mutate: bool = False
) -> AgentTask:
    run = graph_scope(database, scope, mutate=mutate)
    task = database.get(AgentTask, task_id, with_for_update=mutate, populate_existing=True)
    if task is None or task.run_id != run.id or task.owner_id != scope.sub or task.skill != skill:
        raise HandoffRejected
    return task


def cancel_task(database: Session, task: AgentTask) -> None:
    if task.status in AGENT_TERMINAL:
        return
    task.status = "canceled"
    task.lease_expires_at = None
    dispatch = database.get(RunDispatch, f"agent:{task.id}", with_for_update=True)
    if dispatch is not None:
        dispatch.state = "closed"
