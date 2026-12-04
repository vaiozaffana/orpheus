from asyncio import sleep, timeout, to_thread
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from time import monotonic
from typing import Never
from uuid import UUID, uuid5

from a2a.server.context import ServerCallContext
from a2a.server.events.event_queue import Event
from a2a.server.request_handlers import RequestHandler
from a2a.server.routes.agent_card_routes import create_agent_card_routes
from a2a.server.routes.jsonrpc_routes import create_jsonrpc_routes
from a2a.types import a2a_pb2 as types
from a2a.utils.errors import (
    ContentTypeNotSupportedError,
    InternalError,
    InvalidParamsError,
    PushNotificationNotSupportedError,
    TaskNotCancelableError,
    TaskNotFoundError,
    UnsupportedOperationError,
)
from google.protobuf.json_format import MessageToDict, ParseDict  # type: ignore[import-untyped]
from google.protobuf.struct_pb2 import Value  # type: ignore[import-untyped]
from repo_db.models import AgentTask
from repo_db.production import RunStopped
from repo_queue.handoff import Handoff, ServiceScope, Skill
from sqlalchemy.orm import Session, sessionmaker
from starlette.applications import Starlette
from starlette.routing import Mount

from api.modules.runs import protocol_ledger as ledger
from api.modules.runs.internal import InternalEndpoint, internal_scope

STATES = {
    "submitted": types.TASK_STATE_SUBMITTED,
    "working": types.TASK_STATE_WORKING,
    "completed": types.TASK_STATE_COMPLETED,
    "failed": types.TASK_STATE_FAILED,
    "canceled": types.TASK_STATE_CANCELED,
}
IN_FLIGHT = (types.TASK_STATE_WORKING, types.TASK_STATE_SUBMITTED)


def as_task(task: AgentTask) -> types.Task:
    result = types.Task(
        id=str(task.id),
        context_id=str(task.context_id),
        status=types.TaskStatus(state=STATES[task.status]),
    )
    if task.result is not None and task.status == "completed":
        result.artifacts.append(
            types.Artifact(
                artifact_id=str(uuid5(task.id, "result")),
                name="fixture-result",
                parts=[
                    types.Part(data=ParseDict(task.result, Value()), media_type="application/json")
                ],
            )
        )
    return result


class FixtureAgent(RequestHandler):
    def __init__(self, factory: Callable[[], sessionmaker[Session]], skill: Skill) -> None:
        self.factory = factory
        self.skill = skill

    def accept(self, request: types.SendMessageRequest, scope: ServiceScope) -> types.Task:
        message = request.message
        if (
            message.task_id
            or message.context_id
            or len(message.parts) != 1
            or message.role != types.ROLE_USER
        ):
            raise InvalidParamsError("Supply one versioned handoff part.")
        if request.configuration.HasField("task_push_notification_config"):
            raise PushNotificationNotSupportedError
        accepted_modes = request.configuration.accepted_output_modes
        if accepted_modes and "application/json" not in accepted_modes:
            raise ContentTypeNotSupportedError
        part = message.parts[0]
        if not part.HasField("data") or part.media_type != "application/json":
            raise InvalidParamsError("Supply one JSON data part.")
        try:
            handoff = Handoff.model_validate(MessageToDict(part.data))
            message_id = UUID(message.message_id)
            with self.factory().begin() as database:
                return as_task(ledger.accept(database, scope, self.skill, message_id, handoff))
        except (ValueError, RunStopped):
            raise InvalidParamsError("Invalid or conflicting handoff.") from None

    def retrieve(self, task_id: str, scope: ServiceScope, cancel: bool = False) -> types.Task:
        try:
            with self.factory().begin() as database:
                task = ledger.find_task(database, scope, self.skill, UUID(task_id), mutate=cancel)
                if cancel:
                    if task.status in ("completed", "failed"):
                        raise TaskNotCancelableError
                    ledger.cancel_task(database, task)
                return as_task(task)
        except ValueError:
            raise TaskNotFoundError from None

    async def on_message_send(
        self, params: types.SendMessageRequest, context: ServerCallContext
    ) -> types.Task:
        scope = internal_scope.get()
        task = await to_thread(self.accept, params, scope)
        if params.configuration.return_immediately:
            return task
        try:
            async with timeout(25):
                while task.status.state in IN_FLIGHT:
                    await sleep(0.5)
                    task = await to_thread(self.retrieve, task.id, scope)
        except TimeoutError:
            raise InternalError("Task remains in progress.", data={"taskId": task.id}) from None
        return task

    async def on_get_task(
        self, params: types.GetTaskRequest, context: ServerCallContext
    ) -> types.Task:
        return await to_thread(self.retrieve, params.id, internal_scope.get())

    async def on_cancel_task(
        self, params: types.CancelTaskRequest, context: ServerCallContext
    ) -> types.Task:
        return await to_thread(self.retrieve, params.id, internal_scope.get(), True)

    async def updates(self, task: types.Task, scope: ServiceScope) -> AsyncGenerator[Event]:
        yield task
        deadline = monotonic() + 25
        while task.status.state in IN_FLIGHT:
            if monotonic() >= deadline:
                return
            await sleep(0.5)
            next_task = await to_thread(self.retrieve, task.id, scope)
            if task.status.state != next_task.status.state:
                for artifact in next_task.artifacts:
                    yield types.TaskArtifactUpdateEvent(
                        task_id=task.id,
                        context_id=task.context_id,
                        artifact=artifact,
                        last_chunk=True,
                    )
                yield types.TaskStatusUpdateEvent(
                    task_id=task.id, context_id=task.context_id, status=next_task.status
                )
            task = next_task

    async def on_message_send_stream(
        self, params: types.SendMessageRequest, context: ServerCallContext
    ) -> AsyncGenerator[Event]:
        scope = internal_scope.get()
        task = await to_thread(self.accept, params, scope)
        async with aclosing(self.updates(task, scope)) as stream:
            async for update in stream:
                yield update

    async def on_subscribe_to_task(
        self, params: types.SubscribeToTaskRequest, context: ServerCallContext
    ) -> AsyncGenerator[Event]:
        scope = internal_scope.get()
        task = await to_thread(self.retrieve, params.id, scope)
        async with aclosing(self.updates(task, scope)) as stream:
            async for update in stream:
                yield update

    async def unsupported(self, params: object, context: ServerCallContext) -> Never:
        raise UnsupportedOperationError

    on_list_tasks = unsupported
    on_create_task_push_notification_config = unsupported
    on_delete_task_push_notification_config = unsupported
    on_get_extended_agent_card = unsupported
    on_get_task_push_notification_config = unsupported
    on_list_task_push_notification_configs = unsupported


def agent_mounts(
    factory: Callable[[], sessionmaker[Session]], base_url: str, secret: str
) -> list[Mount]:
    def mount(role: str, skill: Skill, description: str) -> Mount:
        path = f"/internal/{role}"
        card = types.AgentCard(
            name=f"Orpheus {role} fixture",
            description=description,
            version="1.0.0",
            supported_interfaces=[
                types.AgentInterface(
                    url=f"{base_url}{path}/a2a", protocol_binding="JSONRPC", protocol_version="1.0"
                )
            ],
            capabilities=types.AgentCapabilities(streaming=True),
            default_input_modes=["application/json"],
            default_output_modes=["application/json"],
            security_schemes={
                "service": types.SecurityScheme(
                    http_auth_security_scheme=types.HTTPAuthSecurityScheme(
                        scheme="bearer", bearer_format="JWT"
                    )
                )
            },
            security_requirements=[
                types.SecurityRequirement(schemes={"service": types.StringList()})
            ],
            skills=[types.AgentSkill(id=skill, name=skill, description=description, tags=[role])],
        )
        app = Starlette(
            routes=[
                *create_agent_card_routes(card, cache_control="no-store"),
                *create_jsonrpc_routes(FixtureAgent(factory, skill), "/a2a"),
            ]
        )
        return Mount(path, app=InternalEndpoint(app, secret, "orpheus-a2a"))

    return [
        mount("planning", "plan_scenes", "Plan deterministic scenes from the frozen script."),
        mount("execution", "implement_scene", "Produce a validated motion graphics scene."),
    ]
