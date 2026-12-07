import base64
import io
import wave

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from repo_ai.codex import CODEX_VERSION, RunnerReply
from repo_ai.config import AiError, AiSettings
from repo_ai.gateway import approved_base, gateway_request, public_destination
from repo_db import create_session_factory
from repo_db.models import Connection
from sqlalchemy import Engine, select

from api import create_app
from api.modules.connections import router as connection_routes
from api.modules.runs.narration import MAX_BYTES
from api.settings import Settings

BASE = "https://example.com/v1"
OTHER = "https://example.net/inference"
KEY = "fixture-planner-key"
NEXT_KEY = "rotated-fixture-planner-key"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/v1",
        "https://user@example.com/v1",
        "https://example.com/v1?secret",
        "https://example.com/v1#fragment",
        "https://example.com:8443/v1",
        "https://example.com/v1/..",
        "https://example.com/v1//test",
        "https://example.com/v1%2fmodels",
        "https://example.com/v2",
    ],
)
def test_approved_gateway_base(url: str) -> None:
    with pytest.raises(AiError):
        approved_base(AiSettings(ORPHEUS_PLANNING_BASES=[BASE]), url)


def test_check_dns_before_any_http_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = AiSettings(ORPHEUS_PLANNING_BASES=[BASE])
    monkeypatch.setattr(
        "repo_ai.gateway.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("1.1.1.1", 443)),
            (2, 1, 6, "", ("127.0.0.1", 443)),
        ],
    )
    with pytest.raises(AiError, match="planning_endpoint_not_public"):
        gateway_request(settings, BASE, KEY, "models")
    assert public_destination("2606:4700:4700::1111")
    for address in ("::1", "fe80::1", "::ffff:1.1.1.1", "64:ff9b::c0a8:1", "169.254.169.254"):
        assert not public_destination(address)


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (302, "planning_upstream_unavailable"),
        (401, "planning_auth_required"),
        (403, "planning_permission_denied"),
        (429, "planning_quota_exhausted"),
    ],
)
def test_planner_http_pins_destination_and_never_follows_redirect(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    code: str,
) -> None:
    monkeypatch.setattr(
        "repo_ai.gateway.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("1.1.1.1", 443)),
        ],
    )
    calls: list[object] = []

    class Response:
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    class Transport:
        def __init__(self, hostname: str, address: str, timeout: float) -> None:
            calls.append((hostname, address))

        def request(self, method: str, path: str, body: object, headers: dict[str, str]) -> None:
            calls.append((method, path, headers["Authorization"]))

        def getresponse(self) -> Response:
            return Response()

        def close(self) -> None:
            pass

    monkeypatch.setattr(Response, "status", status, raising=False)
    monkeypatch.setattr("repo_ai.gateway.PinnedHTTPSConnection", Transport)
    with pytest.raises(AiError, match=code):
        gateway_request(AiSettings(ORPHEUS_PLANNING_BASES=[BASE]), BASE + "/", KEY, "models")
    assert calls == [("example.com", "1.1.1.1"), ("GET", "/v1/models", f"Bearer {KEY}")]


async def register(client: AsyncClient, name: str) -> str:
    response = await client.post(
        "/api/auth/sign-up/email",
        json={
            "name": name,
            "email": f"{name}@example.com",
            "password": "fixture-password",
        },
    )
    assert response.status_code == 200
    return str(response.json()["user"]["id"])


@pytest.mark.anyio
async def test_connections_are_owner_scoped_and_rotation_invalidates_preflight(
    engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = create_session_factory(engine)
    config = Settings(
        NODE_ENV="test",
        ORPHEUS_PRIVATE_AI_ENABLED=True,
        ORPHEUS_PLANNING_BASES=[BASE, OTHER],
        ORPHEUS_PLANNING_KEY=SecretStr(base64.b64encode(b"k" * 32).decode()),
        ORPHEUS_CODEX_BINDING="fixture-runtime",
        ORPHEUS_CODEX_SOCKET="/unused-fixture.sock",
    )
    calls: list[tuple[str, str, str]] = []

    def discover(
        _settings: object, base: str, key: str, path: str, timeout: float
    ) -> dict[str, object] | None:
        calls.append((base, path, key))
        return {"data": [{"id": key}, {"id": "isolated-model"}]} if base == OTHER else None

    monkeypatch.setattr(connection_routes, "gateway_request", discover)
    monkeypatch.setattr(
        connection_routes, "codex_call", lambda *args: RunnerReply(version=CODEX_VERSION)
    )
    app = create_app(config, factory)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://testserver") as owner,
        AsyncClient(transport=transport, base_url="http://testserver") as other,
    ):
        config.private_ai_owner_id = await register(owner, "operator")
        await register(other, "other")
        body = {
            "provider": "openai_compatible",
            "name": "Test gateway",
            "baseUrl": BASE,
            "modelId": "configured-model",
            "apiKey": KEY,
        }
        created = await owner.post("/connections", json=body)
        assert created.status_code == 201 and KEY not in created.text
        assert created.json()["modelId"] == "configured-model"
        planner = created.json()["id"]
        codex = await owner.post("/connections", json={"provider": "codex"})
        executor = codex.json()["id"]
        assert (await owner.post(f"/connections/{executor}/probe")).json()["status"] == "ready"
        assert (await other.post("/connections", json=body)).status_code == 403
        assert (await other.get("/connections")).json() == []
        assert (await other.get(f"/connections/{planner}/models")).status_code == 404
        assert (await owner.get(f"/connections/{planner}/models")).json() is None
        assert calls == [(BASE, "models", KEY)]
        second = await owner.post(
            "/connections",
            json={
                **body,
                "name": "Separate gateway",
                "baseUrl": OTHER,
                "apiKey": "separate-secret",
                "modelId": "isolated-model",
            },
        )
        assert second.status_code == 201
        assert (await owner.get(f"/connections/{second.json()['id']}/models")).json() == [
            "isolated-model"
        ]
        assert calls[-1] == (OTHER, "models", "separate-secret")

        with factory() as session:
            stored = session.scalar(
                select(Connection).where(Connection.model_id == "configured-model")
            )
            assert stored is not None and stored.credential and KEY not in stored.credential

        project = await owner.post("/projects", json={"title": "Live review"})
        path = f"/projects/{project.json()['id']}"
        script = await owner.post(f"{path}/scripts", json={"content": "One scene."})
        preflight = {
            "scriptRevisionId": script.json()["id"],
            "planningConnectionId": planner,
            "executionConnectionId": executor,
        }
        assert (await owner.post(f"{path}/preflight", json=preflight)).status_code == 409
        preflight["acknowledgeProviderUsage"] = True
        prepared = await owner.post(f"{path}/preflight", json=preflight)
        assert prepared.json()["paymentSource"] == "byok_and_codex_subscription"
        url = f"/connections/{planner}"
        assert (await owner.patch(url, json={"baseUrl": OTHER})).status_code == 409
        rotated = await owner.patch(url, json={"baseUrl": OTHER, "apiKey": NEXT_KEY})
        assert rotated.json()["revision"] == 2 and NEXT_KEY not in rotated.text
        assert (await owner.get(f"{url}/models")).json() == ["isolated-model"]
        assert calls[-1] == (OTHER, "models", NEXT_KEY)
        start = await owner.post(
            f"{path}/runs",
            headers={"Idempotency-Key": "stale-planner"},
            json={"planId": prepared.json()["planId"], "confirmed": True},
        )
        assert start.status_code == 409 and start.json()["error"] == "stale_preflight"


@pytest.mark.anyio
async def test_narration_timing_language_and_owner_binding(
    engine: Engine, tmp_path: object
) -> None:
    config = Settings(NODE_ENV="test", STORAGE_FIXTURE_DIR=str(tmp_path))
    app = create_app(config, create_session_factory(engine))
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://testserver") as owner,
        AsyncClient(transport=transport, base_url="http://testserver") as other,
    ):
        await register(owner, "narrator")
        await register(other, "listener")
        project = await owner.post("/projects", json={"title": "Narrated"})
        path = f"/projects/{project.json()['id']}"
        language = project.json()["language"]
        wrong = "en" if language == "id" else "id"
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x00\x01" * 240_000)
        headers = {"Content-Type": "audio/wav"}
        upload = f"{path}/narration?language={language}"
        assert (
            await other.post(upload, content=buf.getvalue(), headers=headers)
        ).status_code == 404
        assert (
            await owner.post(
                f"{path}/narration?language={wrong}",
                content=buf.getvalue(),
                headers=headers,
            )
        ).status_code == 409
        assert (await owner.post(upload, content=b"malformed", headers=headers)).status_code == 422
        assert (await owner.post(upload, content=b"not audio")).status_code == 415
        assert (
            await owner.post(upload, content=b"a" * (MAX_BYTES + 1), headers=headers)
        ).status_code == 413
        accepted = await owner.post(upload, content=buf.getvalue(), headers=headers)
        assert accepted.status_code == 201 and accepted.json()["durationFrames"] == 900
        script = await owner.post(f"{path}/scripts", json={"content": "Caption timing."})
        body = {
            "scriptRevisionId": script.json()["id"],
            "narrationAssetId": accepted.json()["id"],
        }
        assert (await owner.post(f"{path}/preflight", json=body)).json()["narration"] == "uploaded"
        await owner.patch(path, json={"durationSeconds": 60})
        assert (await owner.post(f"{path}/preflight", json=body)).status_code == 409
