from datetime import timedelta
from logging import getLogger
from uuid import UUID

from repo_db.models import AgentTask, RunDispatch, utc_now
from repo_db.production import LEASE_DURATION, lock_run
from repo_queue.fixture import SceneIntent, plan_scenes, render_scene
from repo_queue.handoff import Handoff, ServiceScope
from sqlalchemy.orm import Session, sessionmaker

from worker.protocol import AGENT_ROLES, ProtocolFailure, call_tool
from worker.settings import Settings

logger = getLogger(__name__)


def claim_agent(database: Session, task_id: UUID) -> AgentTask | None:
    candidate = database.get(AgentTask, task_id)
    if candidate is None:
        return None
    run = lock_run(database, candidate.run_id)
    task = database.get(AgentTask, task_id, with_for_update=True, populate_existing=True)
    if run is None or task is None or run.status != "running" or run.cancel_requested:
        return None
    now = utc_now()
    if task.status not in ("submitted", "working") or (
        task.lease_expires_at is not None and task.lease_expires_at > now
    ):
        return None
    task.status = "working"
    task.attempt += 1
    task.fence += 1
    task.lease_expires_at = now + LEASE_DURATION
    return task


def work(settings: Settings, task: AgentTask) -> dict[str, object]:
    handoff = Handoff.model_validate(task.request)
    scope = ServiceScope(
        sub=task.owner_id,
        role=AGENT_ROLES[handoff.skill],
        run_id=task.run_id,
        fence=task.fence,
        agent_task_id=task.id,
    )
    if task.deadline_at <= utc_now():
        raise ProtocolFailure("Agent task deadline.")
    if handoff.skill == "plan_scenes":
        plan = call_tool(settings, scope, "get_plan_revision", {})
        creative_settings = plan.get("settings")
        content = plan.get("content")
        if not isinstance(content, str) or not isinstance(creative_settings, dict):
            raise ProtocolFailure("Invalid fixture inputs.")
        duration = creative_settings.get("duration_seconds")
        if type(duration) is not int or duration not in (30, 60):
            raise ProtocolFailure("Invalid fixture duration.")
        scenes = plan_scenes(content, duration * 30)
        return {
            "plan_id": plan["plan_id"],
            "script_revision_id": plan["script_revision_id"],
            "scenes": [scene.model_dump(mode="json") for scene in scenes],
        }

    scene = call_tool(settings, scope, "get_scene_spec", {})
    intent = SceneIntent.model_validate(scene["intent"])
    return call_tool(
        settings,
        scope,
        "submit_scene_manifest",
        {
            "operation_key": handoff.budget_reservation_id,
            "revision": scene["revision"],
            "manifest": render_scene(intent),
        },
    )


def process_agent(factory: sessionmaker[Session], settings: Settings, task_id: UUID) -> None:
    with factory.begin() as database:
        attempt = claim_agent(database, task_id)
    if attempt is None:
        return
    try:
        result = work(settings, attempt)
    except Exception as error:
        logger.warning("Agent task %s failed: %s", task_id, type(error).__name__)
        result = None

    with factory.begin() as database:
        run = lock_run(database, attempt.run_id)
        task = database.get(AgentTask, task_id, with_for_update=True, populate_existing=True)
        if (
            run is None
            or task is None
            or run.status != "running"
            or run.cancel_requested
            or task.status != "working"
            or task.fence != attempt.fence
            or task.lease_expires_at is None
            or task.lease_expires_at <= utc_now()
        ):
            return
        task.lease_expires_at = None
        dispatch = database.get(RunDispatch, f"agent:{task_id}", with_for_update=True)
        if dispatch is None:
            raise RuntimeError("Missing agent outbox record.")
        if result is None and task.attempt < 3 and task.deadline_at > utc_now():
            task.status = "submitted"
            dispatch.state = "pending"
            dispatch.available_at = utc_now() + timedelta(seconds=2**task.attempt)
            return
        task.status = "completed" if result is not None else "failed"
        task.result = result
        task.error_code = None if result is not None else "fixture_task_failed"
        dispatch.state = "closed"
        parent = database.get(RunDispatch, f"run:{run.id}", with_for_update=True)
        if parent is not None:
            parent.available_at = utc_now()
