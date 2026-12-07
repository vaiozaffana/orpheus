from datetime import UTC
from typing import Literal, TypedDict
from uuid import UUID, uuid5

from a2a.types import a2a_pb2 as a2a
from google.protobuf.json_format import MessageToDict  # type: ignore[import-untyped]
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from repo_ai.config import AiError
from repo_ai.production import LivePlan
from repo_db.models import (
    AgentTask,
    PreflightPlan,
    ProductionRun,
    ProductionScene,
    RunJob,
    ScriptRevision,
    UsageLedger,
)
from repo_db.production import append_event, require_running
from repo_queue.fixture import SceneIntent, plan_scenes
from repo_queue.handoff import Handoff, ServiceScope, Skill
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from worker.live import validate_storyboard
from worker.protocol import ProtocolFailure, call_tool, get_task, send_task
from worker.render import render_file
from worker.settings import Settings


class State(TypedDict, total=False):
    run_id: str
    task_id: str
    operation_id: str
    scene_id: str
    render_job_id: str


class Storyboard(BaseModel):
    plan_id: UUID
    script_revision_id: UUID
    scenes: list[SceneIntent] = Field(min_length=1, max_length=16)


class FailedAgent(RuntimeError):
    pass


class ProductionGraph:
    def __init__(
        self, factory: sessionmaker[Session], settings: Settings, scope: ServiceScope
    ) -> None:
        self.factory = factory
        self.settings = settings
        self.scope = scope

    def run(self, database: Session) -> ProductionRun:
        return require_running(database, self.scope.run_id, self.scope.fence)

    def progress(self, stage: str, percent: int) -> None:
        with self.factory.begin() as database:
            run = self.run(database)
            if run.stage == stage and run.progress >= percent:
                return
            kind = "stage.started" if run.stage != stage else "progress"
            run.stage = stage
            run.progress = max(run.progress, percent)
            append_event(database, run, kind, stage=stage, progress=run.progress)

    def validate(self, state: State) -> State:
        with self.factory.begin() as database:
            run = self.run(database)
            plan = database.get(PreflightPlan, run.plan_id)
            if plan is None or plan.project_id != run.project_id:
                raise ValueError("Invalid frozen production plan.")
        return {}

    def plan_route(self, state: State) -> Literal["plan_start", "timing"]:
        with self.factory.begin() as database:
            run = self.run(database)
            scene = database.scalar(
                select(ProductionScene.id).where(ProductionScene.run_id == run.id).limit(1)
            )
        return "plan_start" if scene is None else "timing"

    def submit(self, skill: Skill, scene_id: UUID | None = None) -> State:
        with self.factory.begin() as database:
            run = self.run(database)
            plan = database.get(PreflightPlan, run.plan_id)
            scene = database.get(ProductionScene, scene_id) if scene_id else None
            if plan is None or (scene_id is not None and (scene is None or scene.run_id != run.id)):
                raise ValueError("The approved fixture input is missing.")
            revision = scene.revision if scene is not None else 1
            item = str(scene_id) if scene_id else "script"
            key = f"{run.id}:{skill}:{item}:v{revision}:{run.recovery_count}"
            job = database.scalar(select(RunJob).where(RunJob.operation_key == key))
            if job is None:
                job = RunJob(
                    run_id=run.id,
                    scene_id=scene_id,
                    operation_key=key,
                    kind=skill,
                    input_hash=plan.request_hash,
                    status="running",
                    attempt=1,
                    fence=run.fence,
                )
                database.add(job)
                database.flush()
                provider = "fixture"
                if run.graph_version == "live-v1":
                    provider = "openai_compatible" if skill == "plan_scenes" else "codex"
                database.add(UsageLedger(operation_key=key, provider=provider))
            handoff = Handoff(
                project_id=run.project_id,
                run_id=run.id,
                operation_id=job.id,
                plan_revision_id=plan.id,
                scene_id=scene_id,
                scene_revision=revision if scene_id else None,
                skill=skill,
                input_artifact_ids=[plan.script_revision_id],
                expected_output_schema=(
                    (
                        "live-storyboard-v1"
                        if run.graph_version == "live-v1"
                        else "fixture-storyboard-v1"
                    )
                    if skill == "plan_scenes"
                    else "uss-scene-v1"
                ),
                constraints="live-v1"
                if run.graph_version == "live-v1"
                else "captions-only-fixture-v1",
                deadline_at=run.deadline_at.replace(tzinfo=UTC),
                budget_reservation_id=key,
                trace_id=run.id,
            )
        task = send_task(self.settings, self.scope, handoff, uuid5(handoff.operation_id, "handoff"))
        UUID(task.id)
        with self.factory.begin() as database:
            self.run(database)
            job = database.get(RunJob, handoff.operation_id)
            if job is None or (job.provider_job_id is not None and job.provider_job_id != task.id):
                raise ProtocolFailure("A2A returned conflicting task identifiers.")
            job.provider_job_id = task.id
        return {"task_id": task.id, "operation_id": str(handoff.operation_id)}

    def plan_start(self, state: State) -> State:
        self.progress("planning", 5)
        return self.submit("plan_scenes")

    def collect(self, state: State, skill: Skill) -> dict[str, object]:
        task_id = state["task_id"]
        interrupt({"task_id": task_id})
        task = get_task(self.settings, self.scope, skill, UUID(task_id))
        if task.status.state != a2a.TASK_STATE_COMPLETED:
            with self.factory.begin() as database:
                self.run(database)
                failed = database.get(AgentTask, UUID(task_id))
                if failed is None or failed.run_id != self.scope.run_id:
                    raise ProtocolFailure("The failed task is unavailable.")
                raise FailedAgent(failed.error_code or "fixture_task_failed")
        if len(task.artifacts) != 1 or len(task.artifacts[0].parts) != 1:
            raise ProtocolFailure("Missing typed A2A result.")
        payload = MessageToDict(task.artifacts[0].parts[0].data)
        if not isinstance(payload, dict):
            raise ProtocolFailure("Invalid A2A result.")
        return dict(payload)

    def complete_job(self, database: Session, state: State, run: ProductionRun) -> None:
        job = database.get(RunJob, UUID(state["operation_id"]))
        if job is None or job.run_id != run.id or job.provider_job_id != state["task_id"]:
            raise ValueError("The job does not match its task.")
        job.status = "succeeded"
        usage = database.get(UsageLedger, job.operation_key)
        if usage is not None:
            usage.status = "settled"

    def plan_collect(self, state: State) -> State:
        storyboard = Storyboard.model_validate(self.collect(state, "plan_scenes"))
        with self.factory.begin() as database:
            run = self.run(database)
            plan = database.get(PreflightPlan, run.plan_id)
            if plan is None or storyboard.plan_id != plan.id:
                raise ProtocolFailure("A2A returned an unexpected plan revision.")
            script = database.get(ScriptRevision, plan.script_revision_id)
            duration = plan.settings["duration_seconds"]
            if (
                script is None
                or storyboard.script_revision_id != script.id
                or type(duration) is not int
            ):
                raise ProtocolFailure("Storyboard failed validation.")
            if run.graph_version == "live-v1":
                limits = LivePlan.model_validate(plan.settings["live"])
                try:
                    validate_storyboard(
                        storyboard.scenes, script.content, duration * 30, limits.max_harness_calls
                    )
                except AiError as error:
                    raise FailedAgent(str(error)) from None
            elif storyboard.scenes != plan_scenes(script.content, duration * 30):
                raise ProtocolFailure("Fixture storyboard failed validation.")
            existing = database.scalar(
                select(ProductionScene.id).where(ProductionScene.run_id == run.id).limit(1)
            )
            if existing is None:
                database.add_all(
                    ProductionScene(
                        run_id=run.id,
                        ordinal=intent.ordinal,
                        intent=intent.model_dump(mode="json"),
                    )
                    for intent in storyboard.scenes
                )
            self.complete_job(database, state, run)
        return {}

    def timing(self, state: State) -> State:
        self.progress("narration", 20)
        return {}

    def scene_route(self, state: State) -> Literal["scene_start", "render_queue"]:
        with self.factory.begin() as database:
            run = self.run(database)
            scene_id = database.scalar(
                select(ProductionScene.id)
                .where(ProductionScene.run_id == run.id, ProductionScene.status != "completed")
                .order_by(ProductionScene.ordinal)
                .limit(1)
            )
        return "render_queue" if scene_id is None else "scene_start"

    def scene_start(self, state: State) -> State:
        self.progress("scenes", 25)
        with self.factory.begin() as database:
            run = self.run(database)
            scene_id = database.scalar(
                select(ProductionScene.id)
                .where(ProductionScene.run_id == run.id, ProductionScene.status != "completed")
                .order_by(ProductionScene.ordinal)
                .limit(1)
            )
        if scene_id is None:
            raise ProtocolFailure("The next fixture scene changed unexpectedly.")
        return {**self.submit("implement_scene", scene_id), "scene_id": str(scene_id)}

    def scene_collect(self, state: State) -> State:
        result = self.collect(state, "implement_scene")
        with self.factory.begin() as database:
            run = self.run(database)
            scene = database.get(ProductionScene, UUID(state["scene_id"]))
            if (
                scene is None
                or scene.run_id != run.id
                or scene.status != "completed"
                or result.get("scene_id") != str(scene.id)
                or result.get("revision") != scene.revision
                or result.get("checksum") != scene.spec_checksum
            ):
                raise ProtocolFailure("A2A returned an invalid scene artifact.")
            self.complete_job(database, state, run)
            total = database.scalar(
                select(func.count())
                .select_from(ProductionScene)
                .where(ProductionScene.run_id == run.id)
            )
            progress = 25 + (scene.ordinal + 1) * 50 // (total or 1)
        self.progress("scenes", progress)
        return {}

    def render_queue(self, state: State) -> State:
        self.progress("rendering", 80)
        key = f"{self.scope.run_id}:render:v1"
        queued = call_tool(self.settings, self.scope, "enqueue_render", {"operation_key": key})
        job_id = str(queued["job_id"])
        status = call_tool(self.settings, self.scope, "get_render_status", {"job_id": job_id})
        if status["job_id"] != job_id:
            raise ProtocolFailure("MCP returned an unexpected render operation.")
        return {"render_job_id": job_id}

    def render(self, state: State) -> State:
        render_file(
            self.factory,
            self.settings,
            self.scope.run_id,
            self.scope.fence,
            UUID(state["render_job_id"]),
        )
        return {}

    def compile(self, checkpointer: PostgresSaver) -> CompiledStateGraph[State, None, State, State]:
        graph = StateGraph(State)
        graph.add_node("validate", self.validate)
        graph.add_node("plan_start", self.plan_start)
        graph.add_node("plan_collect", self.plan_collect)
        graph.add_node("timing", self.timing)
        graph.add_node("scene_start", self.scene_start)
        graph.add_node("scene_collect", self.scene_collect)
        graph.add_node("render_queue", self.render_queue)
        graph.add_node("render", self.render)
        graph.add_edge(START, "validate")
        graph.add_conditional_edges("validate", self.plan_route)
        graph.add_edge("plan_start", "plan_collect")
        graph.add_edge("plan_collect", "timing")
        graph.add_conditional_edges("timing", self.scene_route)
        graph.add_edge("scene_start", "scene_collect")
        graph.add_conditional_edges("scene_collect", self.scene_route)
        graph.add_edge("render_queue", "render")
        graph.add_edge("render", END)
        return graph.compile(checkpointer=checkpointer)
