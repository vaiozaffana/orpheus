from datetime import timedelta
from typing import Any
from unittest.mock import Mock
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from repo_ai.discovery import SearchRequest, SearchResponse
from repo_ai.search import FixtureSearchProvider
from repo_db import create_session_factory
from repo_db.models import DiscoveryOperation, Project, User, utc_now
from repo_queue.handoff import ServiceScope, service_token
from sqlalchemy import Engine

from api import create_app
from api.settings import Settings

pytestmark = pytest.mark.anyio
SECRET = "fixture-secret-used-only-in-tests-and-never-configured"


@pytest.mark.parametrize("fallback", [False, True])
async def test_mcp_research_budget_and_scope(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, fallback: bool
) -> None:
    factory = create_session_factory(engine)
    app = create_app(
        Settings(
            NODE_ENV="test",
            ORPHEUS_INTERNAL_SECRET=SecretStr(SECRET),
            ORPHEUS_PRIVATE_AI_ENABLED=True,
            ORPHEUS_PRIVATE_AI_OWNER_ID="research-owner",
            ORPHEUS_LIVE_SEARCH_ENABLED=True,
            TAVILY_API_KEY=SecretStr("test-tavily-credential"),
            EXA_API_KEY=SecretStr("test-exa-credential"),
        ),
        factory,
    )
    first = Mock(return_value=SearchResponse(error="search_rate_limited", fallback_safe=True))
    second = Mock(
        return_value=SearchResponse(
            sources=FixtureSearchProvider().search(SearchRequest(), 1).sources
        )
    )
    monkeypatch.setattr("api.modules.discovery.tools.TavilySearchProvider.search", first)
    monkeypatch.setattr("api.modules.discovery.tools.ExaSearchProvider.search", second)
    with factory.begin() as db:
        db.add(User(id="research-owner", name="Owner", email="discovery-owner@example.test"))
        db.flush()
        project = Project(owner_id="research-owner", title="Fixture project")
        db.add(project)
        db.flush()
        request = SearchRequest(
            provider="auto",
            query="the Moon",
            approve_usage=True,
            allow_fallback=fallback,
            max_requests=2 if fallback else 1,
        )
        deadline = utc_now() + timedelta(minutes=2)
        operation = DiscoveryOperation(
            project_id=project.id,
            kind="research",
            status="running",
            idempotency_key="discovery-test",
            request_hash="a" * 64,
            request=request.model_dump(mode="json"),
            deadline_at=deadline,
            lease_expires_at=deadline,
            fence=1,
        )
        db.add(operation)
        db.flush()
    scope = ServiceScope(role="research", sub="research-owner", run_id=operation.id, fence=1)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client,
    ):

        async def tool(actor: ServiceScope, provider: str) -> dict[str, Any]:
            response = await client.post(
                "/internal/mcp",
                headers={
                    "Authorization": f"Bearer {service_token(SECRET, 'orpheus-mcp', actor)}",
                    "Accept": "application/json, text/event-stream",
                    "MCP-Protocol-Version": "2025-11-25",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "search_topics",
                        "arguments": {"provider": provider},
                    },
                },
            )
            assert response.status_code == 200
            result: dict[str, Any] = response.json()["result"]
            return result

        for unauthorized in ({"sub": "other-user"}, {"fence": 2}, {"role": "graph"}):
            assert (await tool(scope.model_copy(update=unauthorized), "tavily"))["isError"]
        assert (await tool(scope, "exa"))["isError"]
        initial = await tool(scope, "tavily")
        assert initial["structuredContent"]["error"] == "search_rate_limited"
        assert await tool(scope, "tavily") == initial
        result = await tool(scope, "exa")
        assert bool(result.get("isError")) != fallback
        if fallback:
            assert await tool(scope, "exa") == result
        assert (await tool(scope, "fixture"))["isError"]
    first.assert_called_once()
    assert second.call_count == int(fallback)


async def test_owned_operation_replay_and_manual_revisions(engine: Engine) -> None:
    factory = create_session_factory(engine)
    app = create_app(Settings(NODE_ENV="test"), factory)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as owner,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as outsider,
    ):
        for client, name in ((owner, "creator"), (outsider, "outsider")):
            signup = await client.post(
                "/api/auth/sign-up/email",
                json={
                    "name": name,
                    "email": f"{name}@example.com",
                    "password": "fixture-password",
                },
            )
            assert signup.status_code == 200
        created = await owner.post("/projects", json={"title": "Discovery test"})
        url = f"/projects/{created.json()['id']}"
        key = {"Idempotency-Key": "fixture-research"}
        initial = await owner.post(f"{url}/research", headers=key, json={"category": "evergreen"})
        assert initial.status_code == 202
        replay = await owner.post(f"{url}/research", headers=key, json={"category": "evergreen"})
        assert replay.json() == initial.json()
        clash = await owner.post(f"{url}/research", headers=key, json={"category": "trending"})
        assert clash.status_code == 409
        operation_id = initial.json()["id"]
        assert (await outsider.get(f"/research/{operation_id}")).status_code == 404
        assert (await outsider.get(f"{url}/discovery")).status_code == 404
        selected = await owner.put(f"{url}/topic", json={"title": "A manual topic"})
        assert selected.json()["origin"] == "manual"
        generation = await owner.post(
            f"{url}/scripts/generate", json={}, headers={"Idempotency-Key": "fixture-script"}
        )
        assert generation.status_code == 202
        assert (await outsider.get(f"/operations/{generation.json()['id']}")).status_code == 404
        for index in (1, 2):
            revision = await owner.post(f"{url}/scripts", json={"content": f"Version {index}"})
            assert revision.status_code == 201 and revision.json()["revision"] == index
            assert revision.json()["inputMode"] == "manual"
        with factory() as db:
            row = db.get(DiscoveryOperation, UUID(operation_id))
            assert row is not None and row.calls == {}
