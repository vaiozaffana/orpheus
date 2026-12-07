import json
from hashlib import sha256
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from repo_db import create_session_factory
from repo_db.models import RunDispatch, RunEvent
from repo_db.models import Session as AccountSession
from sqlalchemy import Engine, select

from api import create_app
from api.modules.runs.router import event_page
from api.settings import Settings

pytestmark = pytest.mark.anyio


async def test_start_replay_cancellation_and_owner_isolation(engine: Engine) -> None:
    sessions = create_session_factory(engine)
    app = create_app(Settings(NODE_ENV="test"), sessions)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as owner,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as other,
    ):
        for client, name in ((owner, "producer"), (other, "viewer")):
            registration = await client.post(
                "/api/auth/sign-up/email",
                json={"name": name, "email": f"{name}@example.com", "password": "fixture-password"},
            )
            assert registration.status_code == 200
        project = await owner.post("/projects", json={"title": "A durable run"})
        url = f"/projects/{project.json()['id']}"
        script = await owner.post(f"{url}/scripts", json={"content": "A manual script."})
        preview = {"scriptRevisionId": script.json()["id"]}
        assert (await other.post(f"{url}/preflight", json=preview)).status_code == 404
        prepared = await owner.post(f"{url}/preflight", json=preview)
        assert prepared.status_code == 201
        assert prepared.json()["paymentSource"] == "demo"
        first_plan = {"planId": prepared.json()["planId"], "confirmed": True}

        await owner.patch(url, json={"durationSeconds": 60})
        key = {"Idempotency-Key": "the-first-run"}
        stale = await owner.post(f"{url}/runs", json=first_plan, headers=key)
        assert stale.status_code == 409
        assert stale.json()["error"] == "stale_preflight"
        prepared = await owner.post(f"{url}/preflight", json=preview)
        body = {"planId": prepared.json()["planId"], "confirmed": True}
        assert (await owner.post(f"{url}/runs", json=body)).status_code == 400
        accepted = await owner.post(f"{url}/runs", json=body, headers=key)
        assert accepted.status_code == 202
        assert accepted.json()["status"] == "queued"
        duplicate = await owner.post(f"{url}/runs", json=body, headers=key)
        assert duplicate.json() == accepted.json()
        clash = await owner.post(f"{url}/runs", json=first_plan, headers=key)
        assert clash.json()["error"] == "idempotency_conflict"

        another = (await owner.post("/projects", json={"title": "Another project"})).json()["id"]
        another_url = f"/projects/{another}"
        another_script = (
            await owner.post(
                f"{another_url}/scripts",
                json={
                    "content": "Another manual script.",
                },
            )
        ).json()["id"]
        another_plan = (
            await owner.post(
                f"{another_url}/preflight",
                json={
                    "scriptRevisionId": another_script,
                },
            )
        ).json()["planId"]
        denied = await owner.post(
            f"{another_url}/runs",
            headers={"Idempotency-Key": "second-run"},
            json={"planId": another_plan, "confirmed": True},
        )
        assert denied.status_code == 409 and denied.json()["error"] == "owner_capacity_reached"

        run_url = f"/runs/{accepted.json()['runId']}"
        assert (await other.get(run_url)).status_code == 404
        assert (await other.get(f"{run_url}/events")).status_code == 404
        assert (await other.post(f"{run_url}/cancel")).status_code == 404
        cancelled = await owner.post(f"{run_url}/cancel")
        assert cancelled.json()["status"] == "cancelled"
        assert (await owner.post(f"{run_url}/cancel")).status_code == 202
        assert (await owner.post(f"{run_url}/resume")).status_code == 409
        assert (await owner.get(run_url)).json()["lastEventSeq"] == 2

        replay = await owner.get(f"{run_url}/events", headers={"Last-Event-ID": "1"})
        assert replay.status_code == 200
        assert replay.headers["content-type"].startswith("text/event-stream")
        rows = replay.text.splitlines()
        assert rows[:2] == ["id: 2", "event: run.cancelled"]
        data = json.loads(rows[2].removeprefix("data: "))
        assert data["schemaVersion"] == 1 and data["payload"]["status"] == "cancelled"
        assert "id: 1" not in rows

        token = owner.cookies.get("session")
        assert token is not None
        with sessions() as database:
            original = database.scalar(
                select(AccountSession).where(
                    AccountSession.token == sha256(token.encode()).hexdigest()
                )
            )
            assert original is not None
            account_id, session_id = original.user_id, original.id
        run_id = UUID(accepted.json()["runId"])
        events, closed = event_page(sessions, run_id, account_id, session_id, 0)
        assert len(events) == 2 and closed
        assert (await owner.post("/api/auth/sign-out")).status_code == 200
        assert event_page(sessions, run_id, account_id, session_id, 0) == ([], True)

    with sessions() as database:
        assert len(database.scalars(select(RunDispatch)).all()) == 1
        assert len(database.scalars(select(RunEvent)).all()) == 2
