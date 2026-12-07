from asyncio import create_task, sleep
from datetime import UTC, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from repo_db import create_session_factory
from repo_db.models import (
    AgentInbox,
    AgentTask,
    PreflightPlan,
    ProductionRun,
    ProductionScene,
    Project,
    RunDispatch,
    RunEvent,
    RunJob,
    ScriptRevision,
    ToolInvocation,
    UsageLedger,
    User,
    utc_now,
)
from repo_queue.fixture import plan_scenes, render_scene
from repo_queue.handoff import Handoff, ServiceScope, service_token
from sqlalchemy import Engine, select

from api import create_app
from api.settings import Settings

pytestmark = pytest.mark.anyio
SECRET = "fixture-secret-used-only-in-tests-and-never-configured"


async def test_protocol_discovery_and_durable_handoff(engine: Engine) -> None:
    factory = create_session_factory(engine)
    with factory.begin() as database:
        user = User(id="protocol-owner", name="Owner", email="owner@protocol.example")
        database.add(user)
        database.flush()
        project = Project(owner_id=user.id, title="Fixture")
        database.add(project)
        database.flush()
        script = ScriptRevision(project_id=project.id, revision=1, content="A fixture.")
        database.add(script)
        database.flush()
        deadline = utc_now() + timedelta(minutes=4)
        plan = PreflightPlan(
            project_id=project.id,
            script_revision_id=script.id,
            settings={"duration_seconds": 30},
            expires_at=deadline,
            request_hash="a" * 64,
        )
        database.add(plan)
        database.flush()
        run = ProductionRun(
            project_id=project.id,
            owner_id=user.id,
            plan_id=plan.id,
            idempotency_key="test-protocol-run",
            status="running",
            fence=1,
            lease_expires_at=deadline,
            deadline_at=deadline,
        )
        database.add(run)
        database.flush()
        job = RunJob(
            kind="plan_scenes", run_id=run.id, operation_key="test-plan", input_hash="b" * 64
        )
        database.add(job)
        database.flush()
        database.add(UsageLedger(operation_key=job.operation_key))

    actor = ServiceScope(role="graph", run_id=run.id, sub=user.id, fence=1)
    rpc_headers = {
        "Authorization": f"Bearer {service_token(SECRET, 'orpheus-a2a', actor)}",
        "A2A-Version": "1.0",
    }
    tool_headers = {
        "Authorization": f"Bearer {service_token(SECRET, 'orpheus-mcp', actor)}",
        "Accept": "application/json, text/event-stream",
    }
    rpc_url = "/internal/planning/a2a"
    mcp_url = "/internal/mcp"
    app = create_app(Settings(NODE_ENV="test", ORPHEUS_INTERNAL_SECRET=SecretStr(SECRET)), factory)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client,
    ):
        card_url = "/internal/planning/.well-known/agent-card.json"
        assert (await client.get(card_url)).status_code == 401
        card = await client.get(card_url, headers=rpc_headers)
        assert card.status_code == 200
        assert card.json()["supportedInterfaces"][0]["protocolVersion"] == "1.0"
        assert card.json()["skills"][0]["id"] == "plan_scenes"
        origin = {"Origin": "http://127.0.0.1", **rpc_headers}
        assert (await client.get(card_url, headers=origin)).status_code == 403
        message = Handoff(
            project_id=project.id,
            run_id=run.id,
            operation_id=job.id,
            plan_revision_id=plan.id,
            skill="plan_scenes",
            input_artifact_ids=[script.id],
            expected_output_schema="fixture-storyboard-v1",
            constraints="captions-only-fixture-v1",
            deadline_at=deadline.replace(tzinfo=UTC),
            budget_reservation_id=job.operation_key,
            trace_id=run.id,
        )
        payload = message.model_dump(mode="json")
        params: dict[str, object] = {
            "message": {
                "messageId": str(uuid4()),
                "role": "ROLE_USER",
                "parts": [{"mediaType": "application/json", "data": payload}],
            },
            "configuration": {"returnImmediately": True},
        }
        envelope = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendMessage",
            "params": params,
        }
        first = await client.post(rpc_url, json=envelope, headers=rpc_headers)
        task = first.json()["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_SUBMITTED"
        duplicate = await client.post(rpc_url, json=envelope, headers=rpc_headers)
        assert duplicate.json()["result"]["task"]["id"] == task["id"]
        payload["trace_id"] = str(uuid4())
        conflict = await client.post(rpc_url, json=envelope, headers=rpc_headers)
        assert "error" in conflict.json()
        wrong_scope = actor.model_copy(update={"sub": "somebody-else"})
        wrong_headers = {
            **rpc_headers,
            "Authorization": f"Bearer {service_token(SECRET, 'orpheus-a2a', wrong_scope)}",
        }
        read = {"jsonrpc": "2.0", "id": 2, "method": "GetTask", "params": {"id": task["id"]}}
        assert "error" in (await client.post(rpc_url, json=read, headers=wrong_headers)).json()
        assert (await client.post(rpc_url, json=read, headers=rpc_headers)).json()["result"] == task
        blocking_params = {**params, "configuration": {"returnImmediately": False}}
        # The accepted message remains the same across blocking and nonblocking requests.
        payload["trace_id"] = str(run.id)
        pending = create_task(
            client.post(rpc_url, json={**envelope, "params": blocking_params}, headers=rpc_headers)
        )
        await sleep(0.1)
        assert not pending.done()
        cancelled = await client.post(
            rpc_url, json={**read, "method": "CancelTask"}, headers=rpc_headers
        )
        assert cancelled.json()["result"]["status"]["state"] == "TASK_STATE_CANCELED"
        assert (await pending).json()["result"]["task"]["status"]["state"] == "TASK_STATE_CANCELED"
        stream = await client.post(
            rpc_url,
            json={**read, "method": "SubscribeToTask"},
            headers={**rpc_headers, "Accept": "text/event-stream"},
        )
        assert stream.headers["content-type"].startswith("text/event-stream")
        assert "TASK_STATE_CANCELED" in stream.text
        streamed_send = await client.post(
            rpc_url,
            json={**envelope, "method": "SendStreamingMessage"},
            headers={**rpc_headers, "Accept": "text/event-stream"},
        )
        assert streamed_send.headers["content-type"].startswith("text/event-stream")
        assert task["id"] in streamed_send.text and "TASK_STATE_CANCELED" in streamed_send.text

        initialize = await client.post(
            mcp_url,
            headers=tool_headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "fixture-check", "version": "1"},
                },
            },
        )
        assert initialize.json()["result"]["protocolVersion"] == "2025-11-25"
        tool_headers["MCP-Protocol-Version"] = "2025-11-25"
        tools = await client.post(
            mcp_url, headers=tool_headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
        )
        assert {tool["name"] for tool in tools.json()["result"]["tools"]} == {
            "enqueue_render",
            "get_render_status",
        }
        denied = await client.post(
            mcp_url,
            headers=tool_headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_plan_revision", "arguments": {}},
            },
        )
        assert denied.json()["result"]["isError"]

        # Bind a fixture execution actor to its leased task and frozen scene revision.
        intent = plan_scenes("A fixture.", 900)[0]
        with factory.begin() as database:
            scene = ProductionScene(run_id=run.id, ordinal=0, intent=intent.model_dump(mode="json"))
            database.add(scene)
            database.flush()
            execute = RunJob(
                kind="implement_scene",
                run_id=run.id,
                scene_id=scene.id,
                operation_key="fixture-scene",
                input_hash="c" * 64,
            )
            database.add(execute)
            database.flush()
            scene_request = message.model_copy(
                update={
                    "operation_id": execute.id,
                    "scene_id": scene.id,
                    "scene_revision": 1,
                    "skill": "implement_scene",
                    "expected_output_schema": "uss-scene-v1",
                    "budget_reservation_id": execute.operation_key,
                }
            )
            agent_task = AgentTask(
                owner_id=user.id,
                run_id=run.id,
                operation_id=execute.id,
                context_id=uuid4(),
                message_id=uuid4(),
                skill="implement_scene",
                status="working",
                fence=7,
                lease_expires_at=deadline,
                deadline_at=deadline,
                input_hash="d" * 64,
                request=scene_request.model_dump(mode="json"),
            )
            database.add(agent_task)
            database.flush()
        execution_scope = actor.model_copy(
            update={"role": "execution", "agent_task_id": agent_task.id, "fence": 7}
        )
        manifest = render_scene(intent)
        arguments = {"operation_key": execute.operation_key, "revision": 1, "manifest": manifest}

        async def submit(actor_scope: ServiceScope = execution_scope) -> dict[str, object]:
            credential = service_token(SECRET, "orpheus-mcp", actor_scope)
            response = await client.post(
                mcp_url,
                headers={**tool_headers, "Authorization": f"Bearer {credential}"},
                json={
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "submit_scene_manifest", "arguments": arguments},
                },
            )
            return dict(response.json()["result"])

        assert (await submit(execution_scope.model_copy(update={"sub": "somebody-else"})))[
            "isError"
        ]
        assert (await submit(execution_scope.model_copy(update={"fence": 6})))["isError"]
        saved = await submit()
        assert not saved["isError"]
        assert (await submit())["structuredContent"] == saved["structuredContent"]
        manifest["background"] = "#ffffff"
        assert (await submit())["isError"]
        arguments["revision"] = 2
        assert (await submit())["isError"]

        with factory.begin() as database:
            earlier = database.get(ProductionScene, scene.id)
            assert earlier is not None
            earlier.status = "pending"
            database.add(
                ProductionScene(
                    run_id=run.id,
                    ordinal=1,
                    intent=intent.model_dump(mode="json"),
                    status="completed",
                    spec=earlier.spec,
                    spec_checksum=earlier.spec_checksum,
                )
            )
        premature_render = await client.post(
            mcp_url,
            headers=tool_headers,
            json={
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "enqueue_render",
                    "arguments": {"operation_key": f"{run.id}:render:v1"},
                },
            },
        )
        assert premature_render.status_code == 200 and premature_render.json()["result"]["isError"]

    with factory() as database:
        assert len(database.scalars(select(AgentInbox)).all()) == 1
        assert len(database.scalars(select(AgentTask)).all()) == 2
        assert len(database.scalars(select(RunDispatch)).all()) == 1
        assert len(database.scalars(select(ToolInvocation)).all()) == 1
        assert len(database.scalars(select(RunEvent)).all()) == 1
        assert database.scalar(select(RunJob).where(RunJob.kind == "render")) is None
