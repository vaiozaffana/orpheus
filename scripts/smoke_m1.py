"""Render a real fixture through an isolated project and verify private delivery."""

from argparse import ArgumentParser
from hashlib import sha256
from os import environ
from pathlib import Path
from subprocess import PIPE, run
from sys import executable
from uuid import uuid4

from anyio import run as run_async
from api import create_app
from api.settings import Settings
from httpx import ASGITransport, AsyncClient

ROOT = Path(__file__).resolve().parents[1]


async def smoke(database_url: str, output: Path) -> None:
    directory = output / "private-storage"
    settings = Settings(
        NODE_ENV="development",
        DATABASE_URL=database_url,
        STORAGE_BACKEND="fixture",
        STORAGE_FIXTURE_DIR=str(directory),
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as owner,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as other,
    ):
        for client in (owner, other):
            registration = await client.post(
                "/api/auth/sign-up/email",
                json={
                    "name": "M1 Smoke",
                    "email": f"m1-{uuid4()}@example.com",
                    "password": str(uuid4()),
                },
            )
            assert registration.status_code == 200
        project = await owner.post("/projects", json={"title": "Local animation smoke"})
        assert project.status_code == 201
        project_id = project.json()["id"]
        script = await owner.post(
            f"/projects/{project_id}/scripts",
            json={
                "content": "Small steps make big changes. Start with two minutes, make it easy "
                "to begin, and build from there. Experiment with one change today and see what "
                "you can learn."
            },
        )
        assert script.status_code == 201

        render = run(
            [executable, "scripts/render_project_fixture.py", project_id],
            cwd=ROOT / "apps/api",
            env={
                **environ,
                "NODE_ENV": "development",
                "DATABASE_URL": database_url,
                "STORAGE_BACKEND": "fixture",
                "STORAGE_FIXTURE_DIR": str(directory),
            },
            check=True,
            stdout=PIPE,
            text=True,
            timeout=470,
        )
        asset_id = render.stdout.strip()
        detail = await owner.get(f"/projects/{project_id}")
        assert detail.status_code == 200
        asset = detail.json()["assets"][0]
        assert asset["id"] == asset_id and asset["scriptRevisionId"] == script.json()["id"]
        assert asset["durationFrames"] == 900
        download = f"/assets/{asset_id}/download"
        assert (await other.get(f"/projects/{project_id}")).status_code == 404
        assert (await other.get(download)).status_code == 404
        downloaded = await owner.get(download)
        assert downloaded.status_code == 200 and downloaded.headers["content-type"] == "video/mp4"
        assert downloaded.headers["cache-control"] == "private, no-store"
        (output / "verified.mp4").write_bytes(downloaded.content)
        print("M1 passed: owner downloaded the verified 900-frame MP4, second account denied.")
        print(f"SHA-256 {sha256(downloaded.content).hexdigest()}")


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for smoke artifacts")
    target = parser.parse_args().output.resolve()
    database_url = environ.get("M1_SMOKE_DATABASE_URL")
    if not database_url:
        parser.error("Set M1_SMOKE_DATABASE_URL to an isolated migrated database.")
    target.mkdir(mode=0o700)
    run_async(smoke, database_url, target)


if __name__ == "__main__":
    main()
