from asyncio import run as run_async
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import httpx2
from a2a.types import a2a_pb2 as a2a
from google.protobuf.json_format import MessageToDict, ParseDict  # type: ignore[import-untyped]
from google.protobuf.struct_pb2 import Value  # type: ignore[import-untyped]
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from repo_queue.handoff import Handoff, ServiceScope, Skill, service_token

from worker.settings import Settings

MCP_REVISION = "2025-11-25"
AGENT_ROLES: dict[Skill, Literal["planning", "execution"]] = {
    "plan_scenes": "planning",
    "implement_scene": "execution",
}


class ProtocolFailure(RuntimeError):
    pass


def base_url(settings: Settings) -> str:
    url = urlsplit(settings.internal_url)
    if (
        url.scheme != "http"
        or url.hostname not in ("localhost", "127.0.0.1", "::1")
        or url.username is not None
        or url.password is not None
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise ProtocolFailure("Unsupported internal endpoint.")
    return settings.internal_url.rstrip("/")


def rpc(
    settings: Settings, scope: ServiceScope, skill: Skill, method: str, params: object
) -> object:
    token = service_token(settings.internal_secret.get_secret_value(), "orpheus-a2a", scope)
    url = f"{base_url(settings)}/internal/{AGENT_ROLES[skill]}/a2a"
    with httpx.Client(timeout=8, trust_env=False) as client:
        response = client.post(
            url,
            headers={"Authorization": f"Bearer {token}", "A2A-Version": "1.0"},
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": MessageToDict(params)},
        )
    if response.is_error:
        raise ProtocolFailure(f"A2A HTTP {response.status_code}")
    body = response.json()
    if not isinstance(body, dict) or "result" not in body:
        raise ProtocolFailure(f"A2A rejected {method}.")
    return body["result"]


def send_task(
    settings: Settings, scope: ServiceScope, handoff: Handoff, message_id: UUID
) -> a2a.Task:
    part = a2a.Part(
        data=ParseDict(handoff.model_dump(mode="json"), Value()), media_type="application/json"
    )
    request = a2a.SendMessageRequest(
        message=a2a.Message(role=a2a.ROLE_USER, message_id=str(message_id), parts=[part]),
        configuration=a2a.SendMessageConfiguration(return_immediately=True),
    )
    result = rpc(settings, scope, handoff.skill, "SendMessage", request)
    if not isinstance(result, dict) or "task" not in result:
        raise ProtocolFailure("A2A did not accept a durable task.")
    task = a2a.Task()
    ParseDict(result["task"], task)
    return task


def get_task(settings: Settings, scope: ServiceScope, skill: Skill, task_id: UUID) -> a2a.Task:
    result = rpc(settings, scope, skill, "GetTask", a2a.GetTaskRequest(id=str(task_id)))
    task = a2a.Task()
    ParseDict(result, task)
    return task


async def call_tool_async(
    settings: Settings, scope: ServiceScope, name: str, arguments: dict[str, object]
) -> dict[str, object]:
    secret = settings.internal_secret.get_secret_value()
    headers = {"Authorization": f"Bearer {service_token(secret, 'orpheus-mcp', scope)}"}
    async with (
        httpx2.AsyncClient(headers=headers, timeout=8, trust_env=False) as http_client,
        streamable_http_client(
            f"{base_url(settings)}/internal/mcp", http_client=http_client, terminate_on_close=False
        ) as streams,
        ClientSession(streams[0], streams[1], read_timeout_seconds=8) as session,
    ):
        negotiation = await session.initialize()
        if negotiation.protocol_version != MCP_REVISION:
            raise ProtocolFailure("The MCP server negotiated an unsupported version.")
        result = await session.call_tool(name, arguments)
        output = result.structured_content
        if result.is_error or output is None:
            raise ProtocolFailure(f"MCP rejected {name}.")
        return dict(output)


def call_tool(
    settings: Settings, scope: ServiceScope, name: str, arguments: dict[str, object]
) -> dict[str, object]:
    return run_async(call_tool_async(settings, scope, name, arguments))
