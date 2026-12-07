"""Exercise private release controls against disposable loopback services."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
from pathlib import Path
from ssl import create_default_context
from urllib.parse import urlsplit
from uuid import uuid4

from httpx import Client, HTTPTransport
from repo_db import create_engine, create_session_factory
from repo_db.models import Project, RenderAsset, RunEvent
from sqlalchemy import select, text


def prove_controls(base: str) -> None:
    with Client(base_url=base, timeout=10, trust_env=False) as owner:
        registered = owner.post(
            "/api/auth/sign-up/email",
            json={
                "name": "Release fixture",
                "email": "release-fixture@example.com",
                "password": "offline-fixture-password",
            },
        )
        assert registered.status_code == 200
        assert len(registered.headers["X-Request-ID"]) == 32
        assert registered.headers["Cache-Control"] == "no-store"
        projects = []
        for title in ("First project", "Second project"):
            response = owner.post("/projects", json={"title": title})
            assert response.status_code == 201
            url = f"/projects/{response.json()['id']}"
            script = owner.post(f"{url}/scripts", json={"content": f"Manual script for {title}."})
            assert script.status_code == 201
            preflight = owner.post(
                f"{url}/preflight", json={"scriptRevisionId": script.json()["id"]}
            )
            assert preflight.status_code == 201
            projects.append((url, preflight.json()["planId"]))

        def enqueue(plan: tuple[str, str]) -> tuple[int, dict[str, str]]:
            url, plan_id = plan
            response = owner.post(
                f"{url}/runs",
                headers={"Idempotency-Key": uuid4().hex},
                json={
                    "planId": plan_id,
                    "confirmed": True,
                },
            )
            return response.status_code, response.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            accepted, denied = sorted(pool.map(enqueue, projects), key=lambda pair: pair[0])
        assert accepted[0] == 202 and denied == (409, {"error": "owner_capacity_reached"})
        assert owner.post(f"/runs/{accepted[1]['runId']}/cancel").status_code == 202

    with Client(
        base_url=base,
        transport=HTTPTransport(local_address="127.0.0.2"),
        timeout=20,
    ) as outsider:

        def try_login(index: int) -> int:
            response = outsider.post(
                "/api/auth/sign-in/email",
                json={
                    "email": f"fixture-{index}@example.com",
                    "password": "offline-fixture-password",
                },
            )
            if response.status_code == 429:
                assert response.json() == {"error": "rate_limited"}
                assert 0 < int(response.headers["Retry-After"]) <= 900
            return response.status_code

        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(try_login, range(12)))
        assert outcomes.count(401) == 10 and outcomes.count(429) == 2
        assert outsider.get("/health/ready").status_code == 200
    print(
        "PostgreSQL admitted one concurrent owner run. "
        "Redis admitted ten concurrent login attempts."
    )


def prove_restore(database_url: str, root: Path) -> None:
    engine = create_engine(database_url)
    try:
        with create_session_factory(engine)() as database:
            assets = database.scalars(
                select(RenderAsset).join(Project).where(Project.deleted_at.is_(None))
            ).all()
            assert assets
            for asset in assets:
                path = root / sha256(asset.object_key.encode()).hexdigest()
                with path.open("rb") as file:
                    assert file_digest(file, "sha256").hexdigest() == asset.checksum
                if asset.run_id is not None:
                    assert database.scalar(
                        select(RunEvent.seq).where(RunEvent.run_id == asset.run_id).limit(1)
                    )
            if any(asset.run_id is not None for asset in assets):
                assert database.scalar(text("SELECT count(*) FROM checkpoints"))
            print(f"Restored and verified {len(assets)} MP4 files and available workflow history.")
    finally:
        engine.dispose()


def prove_https(origin: str, ca_path: str) -> None:
    with Client(
        base_url=origin, verify=create_default_context(cafile=ca_path), trust_env=False
    ) as client:
        assert client.get("/projects/example?step=review").status_code == 200
        assert client.get("/api/health/ready").status_code == 200
        assert client.post("/api/internal/mcp").status_code == 404
        assert client.get("/api/unknown-route").status_code == 404
        response = client.post(
            "/api/api/auth/sign-in/email",
            headers={"Origin": origin},
            json={
                "email": "creator@example.com",
                "password": "offline-fixture-password",
            },
        )
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert all(value in cookie for value in ("httponly", "secure", "samesite=lax"))
        assert client.get("/api/session").status_code == 200
        project = next(
            item for item in client.get("/api/projects").json() if item["title"] == "M4 Moon phases"
        )
        project_url = f"/api/projects/{project['id']}"
        asset_id = client.get(project_url).json()["assets"][0]["id"]
        download = f"/api/assets/{asset_id}/download"
        assert client.get(download).status_code == 200
        run_id = client.get(f"{project_url}/runs/latest").json()["runId"]
        events = client.get(f"/api/runs/{run_id}/events", headers={"Last-Event-ID": "1"})
        assert events.status_code == 200
        assert events.text.startswith("id: 2\n") and "event: run.completed" in events.text
        assert (
            client.post(
                "/api/api/auth/sign-out", headers={"Origin": "https://other.example"}
            ).status_code
            == 403
        )
        assert client.get(download).status_code == 200
        assert client.post("/api/api/auth/sign-out", headers={"Origin": origin}).status_code == 200
        assert client.get(download).status_code == 401
        viewer = client.post(
            "/api/api/auth/sign-in/email",
            headers={"Origin": origin},
            json={"email": "viewer@example.com", "password": "offline-fixture-password"},
        )
        assert viewer.status_code == 200
        assert client.get(download).status_code == 404
    print(
        "Private HTTPS proxy served secure cookies and owner-only MP4, "
        "replayed SSE and isolated internal paths."
    )


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--api-url")
    group.add_argument("--restore", nargs=2, metavar=("DATABASE_URL", "ARTIFACT_DIRECTORY"))
    group.add_argument("--https", nargs=2, metavar=("ORIGIN", "CA_CERTIFICATE"))
    args = parser.parse_args()
    if args.api_url:
        target = urlsplit(args.api_url)
        if target.scheme != "http" or target.hostname != "127.0.0.1":
            parser.error("Use only an isolated 127.0.0.1 HTTP fixture.")
        prove_controls(args.api_url)
    elif args.restore:
        prove_restore(args.restore[0], Path(args.restore[1]))
    else:
        target = urlsplit(args.https[0])
        if target.scheme != "https" or target.hostname not in {"localhost", "127.0.0.1"}:
            parser.error("Use only an isolated HTTPS loopback fixture.")
        prove_https(*args.https)


if __name__ == "__main__":
    main()
