from uuid import UUID

from repo_db.models import (
    AgentTask,
    PreflightPlan,
    ProductionRun,
    ProductionScene,
    RunJob,
    ScriptRevision,
    ToolInvocation,
    UsageLedger,
    utc_now,
)
from repo_db.production import RunStopped, append_event, lock_run, require_running
from repo_queue.fixture import SceneIntent, build_manifest
from repo_queue.handoff import Handoff, Role, ServiceScope
from repo_queue.scene import Scene, SceneManifest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.modules.runs.protocol_ledger import hash_value


class ToolRejected(ValueError):
    pass


def authorized(
    database: Session, scope: ServiceScope, role: Role
) -> tuple[ProductionRun, AgentTask | None]:
    run = lock_run(database, scope.run_id)
    if (
        run is None
        or run.owner_id != scope.sub
        or scope.role != role
        or run.status != "running"
        or run.cancel_requested
        or run.deadline_at <= utc_now()
    ):
        raise ToolRejected
    if role == "graph":
        try:
            return require_running(database, scope.run_id, scope.fence), None
        except RunStopped:
            raise ToolRejected from None
    task = database.get(AgentTask, scope.agent_task_id) if scope.agent_task_id else None
    if (
        task is None
        or task.run_id != run.id
        or task.owner_id != run.owner_id
        or task.fence != scope.fence
        or task.skill != ("plan_scenes" if role == "planning" else "implement_scene")
        or task.status != "working"
        or task.lease_expires_at is None
        or task.lease_expires_at <= utc_now()
        or task.deadline_at <= utc_now()
    ):
        raise ToolRejected
    return run, task


def read_plan(database: Session, scope: ServiceScope) -> dict[str, object]:
    run, _ = authorized(database, scope, "planning")
    plan = database.get(PreflightPlan, run.plan_id)
    script = database.get(ScriptRevision, plan.script_revision_id) if plan else None
    if plan is None or script is None or script.project_id != run.project_id:
        raise ToolRejected
    return {
        "plan_id": str(plan.id),
        "script_revision_id": str(script.id),
        "content": script.content,
        "settings": plan.settings,
    }


def authorized_scene(
    database: Session, scope: ServiceScope
) -> tuple[ProductionRun, ProductionScene, RunJob]:
    run, task = authorized(database, scope, "execution")
    if task is None:
        raise ToolRejected
    handoff = Handoff.model_validate(task.request)
    scene = database.get(ProductionScene, handoff.scene_id) if handoff.scene_id else None
    job = database.get(RunJob, task.operation_id)
    if (
        scene is None
        or scene.run_id != run.id
        or scene.revision != handoff.scene_revision
        or job is None
        or job.run_id != run.id
        or job.scene_id != scene.id
    ):
        raise ToolRejected
    return run, scene, job


def read_scene(database: Session, scope: ServiceScope) -> dict[str, object]:
    _, scene, _ = authorized_scene(database, scope)
    return {"scene_id": str(scene.id), "revision": scene.revision, "intent": scene.intent}


def previous_invocation(
    database: Session, run: ProductionRun, operation_key: str, tool_name: str, args_hash: str
) -> dict[str, object] | None:
    previous = database.scalar(
        select(ToolInvocation).where(
            ToolInvocation.owner_id == run.owner_id,
            ToolInvocation.operation_key == operation_key,
        )
    )
    if previous is None:
        return None
    if (
        previous.run_id != run.id
        or previous.args_hash != args_hash
        or previous.tool_name != tool_name
    ):
        raise ToolRejected
    return previous.result


def submit_scene(
    database: Session, scope: ServiceScope, operation_key: str, revision: int, spec: Scene
) -> dict[str, object]:
    run, scene, job = authorized_scene(database, scope)
    if operation_key != job.operation_key or revision != scene.revision:
        raise ToolRejected
    intent = SceneIntent.model_validate(scene.intent)
    if (
        spec.start_frame != intent.start_frame
        or spec.duration_frames != intent.duration_frames
        or spec.scene_id != f"scene-{intent.ordinal + 1}"
        or spec.transition_out.duration_frames > spec.duration_frames
        or len({layer.id for layer in spec.layers}) != len(spec.layers)
        or (
            run.graph_version == "live-v1"
            and (
                spec.narration_text not in (None, intent.text)
                or not any(layer.animation for layer in spec.layers)
            )
        )
        or any(
            layer.animation is not None
            and not 0
            <= layer.animation.start_frame
            < layer.animation.end_frame
            <= spec.duration_frames
            for layer in spec.layers
        )
    ):
        raise ToolRejected
    payload = spec.model_dump(mode="json")
    digest = hash_value(payload)
    previous = previous_invocation(database, run, operation_key, "submit_scene_manifest", digest)
    if previous is not None:
        return previous
    scene.spec = payload
    scene.spec_checksum = digest
    scene.status = "completed"
    result: dict[str, object] = {
        "scene_id": str(scene.id),
        "revision": scene.revision,
        "checksum": digest,
    }
    database.add(
        ToolInvocation(
            owner_id=run.owner_id,
            run_id=run.id,
            operation_key=operation_key,
            tool_name="submit_scene_manifest",
            args_hash=digest,
            result=result,
        )
    )
    append_event(database, run, "scene.completed", sceneId=str(scene.id), ordinal=scene.ordinal)
    return result


def assemble(database: Session, run: ProductionRun) -> SceneManifest:
    plan = database.get(PreflightPlan, run.plan_id)
    if plan is None:
        raise ToolRejected
    scenes = database.scalars(
        select(ProductionScene)
        .where(ProductionScene.run_id == run.id)
        .order_by(ProductionScene.ordinal)
    ).all()
    specs = []
    for scene in scenes:
        if (
            scene.spec is None
            or scene.status != "completed"
            or scene.spec_checksum != hash_value(scene.spec)
        ):
            raise ToolRejected
        specs.append(scene.spec)
    duration = plan.settings["duration_seconds"]
    if type(duration) is not int:
        raise ToolRejected
    manifest = build_manifest(
        plan.settings["template"],
        duration,
        [SceneIntent.model_validate(scene.intent) for scene in scenes],
        specs,
    )
    audio = plan.settings.get("narration_asset_id")
    if audio is not None:
        manifest.update(audio="uploaded", asset_refs=[audio])
    return SceneManifest.model_validate(manifest)


def enqueue_render(database: Session, scope: ServiceScope, operation_key: str) -> dict[str, object]:
    run, _ = authorized(database, scope, "graph")
    if operation_key != f"{run.id}:render:v1":
        raise ToolRejected
    manifest = assemble(database, run).model_dump(mode="json")
    digest = hash_value(manifest)
    previous = previous_invocation(database, run, operation_key, "enqueue_render", digest)
    if previous is not None:
        return previous
    job = RunJob(
        run_id=run.id,
        operation_key=operation_key,
        input_hash=digest,
        kind="render",
        result=manifest,
    )
    database.add(job)
    database.flush()
    database.add(UsageLedger(operation_key=operation_key))
    result: dict[str, object] = {"job_id": str(job.id), "checksum": digest}
    database.add(
        ToolInvocation(
            owner_id=run.owner_id,
            run_id=run.id,
            operation_key=operation_key,
            tool_name="enqueue_render",
            args_hash=digest,
            result=result,
        )
    )
    return result


def render_status(database: Session, scope: ServiceScope, job_id: UUID) -> dict[str, object]:
    run, _ = authorized(database, scope, "graph")
    job = database.get(RunJob, job_id)
    if job is None or job.run_id != run.id or job.kind != "render":
        raise ToolRejected
    return {"job_id": str(job.id), "status": job.status}
