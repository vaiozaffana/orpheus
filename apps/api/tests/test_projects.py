from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from repo_db import create_session_factory
from repo_db.models import RenderAsset, ScriptRevision
from sqlalchemy import Engine, select

from api import create_app
from api.modules.projects.assets import fixture_object_path
from api.settings import Settings

pytestmark = pytest.mark.anyio


async def register(client: AsyncClient, name: str) -> None:
    response = await client.post(
        "/api/auth/sign-up/email",
        json={
            "email": f"{name}@example.com",
            "name": name,
            "password": "m1-fixture-password",
        },
    )
    assert response.status_code == 200


async def test_project_revisions_and_private_download(engine: Engine, tmp_path: Path) -> None:
    sessions = create_session_factory(engine)
    app = create_app(
        Settings(NODE_ENV="test", STORAGE_BACKEND="fixture", STORAGE_FIXTURE_DIR=str(tmp_path)),
        sessions,
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as owner,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as other,
    ):
        assert (await owner.get("/projects")).status_code == 401
        await register(owner, "owner")
        await register(other, "other")
        created = await owner.post("/projects", json={"title": " Demo "})
        assert created.status_code == 201
        assert created.json()["title"] == "Demo"
        project_id = UUID(created.json()["id"])
        project = f"/projects/{project_id}"
        assert (await owner.get("/projects")).json()[0]["id"] == str(project_id)
        assert (await other.get("/projects")).json() == []
        assert (await other.get(project)).status_code == 404
        assert (await other.patch(project, json={"title": "Changed"})).status_code == 404
        assert (await other.delete(project)).status_code == 404
        assert (await owner.patch(project, json={"title": None})).status_code == 400
        assert (await owner.patch(project, json={"durationSeconds": "30"})).status_code == 400
        updated = await owner.patch(
            project, json={"template": "fact_cards", "language": "id", "durationSeconds": 60}
        )
        assert updated.json()["durationSeconds"] == 60
        assert updated.json()["title"] == "Demo"
        assert (
            await other.post(f"{project}/scripts", json={"content": "Other"})
        ).status_code == 404
        assert (await owner.post(f"{project}/scripts", json={"content": "  "})).status_code == 400
        for revision, content in enumerate(["First script", "Updated script"], start=1):
            saved = await owner.post(f"{project}/scripts", json={"content": content})
            assert saved.status_code == 201
            assert saved.json()["revision"] == revision
        assert (await owner.get(project)).json()["script"]["content"] == "Updated script"

        asset_id = uuid4()
        key = f"projects/{project_id}/renders/{asset_id}.mp4"
        with sessions() as db:
            revisions = db.scalars(
                select(ScriptRevision)
                .where(ScriptRevision.project_id == project_id)
                .order_by(ScriptRevision.revision)
            ).all()
            assert [revision.content for revision in revisions] == [
                "First script",
                "Updated script",
            ]
            db.add(
                RenderAsset(
                    id=asset_id,
                    project_id=project_id,
                    script_revision_id=revisions[1].id,
                    object_key=key,
                    checksum="a" * 64,
                    duration_frames=900,
                )
            )
            db.commit()
        fixture_object_path(str(tmp_path), key).write_bytes(b"download-routing-fixture")
        download = f"/assets/{asset_id}/download"
        assert (await other.get(download, headers={"Range": "bytes=0-3"})).status_code == 404
        result = await owner.get(download, headers={"Range": "bytes=0-3"})
        assert result.status_code == 206
        assert result.content == b"down"
        assert result.headers["cache-control"] == "private, no-store"
        assert (await owner.delete(project)).status_code == 204
        assert (await owner.get(download)).status_code == 404
        assert (await owner.get("/projects")).json() == []
