"""Exercise M2 through a disposable API, PostgreSQL, Redis, and fault-injected worker."""

from argparse import ArgumentParser
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from json import dumps
from os import environ, getpid, kill
from pathlib import Path
from signal import SIGKILL
from socket import create_connection
from time import monotonic, sleep
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from a2a.types.a2a_pb2 import Task
from httpx import Client, TransportError
from repo_db import create_engine, create_session_factory
from repo_db.models import (
    AgentInbox,
    AgentTask,
    ProductionRun,
    ProductionScene,
    Project,
    RenderAsset,
    RunEvent,
    RunJob,
    ToolInvocation,
    UsageLedger,
)
from repo_queue import create_celery
from repo_queue.contracts import RUN_TASK_NAME
from repo_queue.handoff import Handoff, ServiceScope, service_token
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from worker import agent, graph, render
from worker.app import celery_app, settings
from worker.protocol import ProtocolFailure
from worker.settings import Settings

RENDER_PREFIX = "[M2 recovery gate]"
CANCEL_PREFIX = "[M2 cancellation gate]"
CORRUPT_PREFIX = "[M5 corrupt artifact gate]"


def fault_worker(directory: Path) -> None:
    normal_work = agent.work
    normal_renderer = render.run_renderer
    normal_handoff = graph.send_task

    def fault(settings: Settings, task: AgentTask) -> dict[str, object]:
        engine = create_engine(settings.database_url)
        try:
            with create_session_factory(engine)() as database:
                job = database.get(RunJob, task.operation_id)
                run = database.get(ProductionRun, task.run_id)
                assert job is not None and run is not None
                project = database.get(Project, run.project_id)
                assert project is not None
                title = project.title
                scene = database.get(ProductionScene, job.scene_id) if job.scene_id else None
                ordinal = scene.ordinal if scene else None
        finally:
            engine.dispose()
        if title.startswith(CANCEL_PREFIX):
            sleep(5)
        if title.startswith(RENDER_PREFIX) and ordinal == 1 and job.operation_key.endswith(":0"):
            raise RuntimeError("Smoke injection before the second scene is published.")
        result = normal_work(settings, task)
        if title.startswith(RENDER_PREFIX) and ordinal == 0:
            marker = directory / f"worker-killed-{task.run_id}"
            try:
                with marker.open("x", encoding="utf-8") as file:
                    file.write(str(getpid()))
            except FileExistsError:
                return result
            # The MCP tool committed this scene. The Celery delivery is still unacknowledged.
            kill(getpid(), SIGKILL)
        return result

    def fault_after_video(
        args: list[str],
        storage: Path,
        factory: sessionmaker[Session],
        run_id: UUID,
        fence: int,
    ) -> int:
        if args[0] != "src/render.ts":
            return normal_renderer(args, storage, factory, run_id, fence)
        with factory() as database:
            run = database.get(ProductionRun, run_id)
            project = database.get(Project, run.project_id) if run else None
            title = project.title if project else ""
        path = storage / sha256(args[2].encode()).hexdigest()
        if title.startswith(CORRUPT_PREFIX):
            path.write_bytes(b"Invalid fixture MP4")
            return 0
        status = normal_renderer(args, storage, factory, run_id, fence)
        if status or not title.startswith(RENDER_PREFIX):
            return status
        marker = directory / f"renderer-killed-{run_id}"
        with marker.open("x", encoding="utf-8") as file:
            file.write(str(path.stat().st_mtime_ns))
        # Fixture storage already atomically published the output. SQL has no asset reference yet.
        kill(getpid(), SIGKILL)
        return status

    def fault_handoff(
        settings: Settings,
        scope: ServiceScope,
        handoff: Handoff,
        message_id: UUID,
    ) -> Task:
        engine = create_engine(settings.database_url)
        try:
            with create_session_factory(engine)() as database:
                project = database.get(Project, handoff.project_id)
                eligible = (
                    project is not None
                    and project.title.startswith(RENDER_PREFIX)
                    and handoff.skill == "plan_scenes"
                )
        finally:
            engine.dispose()
        if not eligible:
            return normal_handoff(settings, scope, handoff, message_id)
        before = directory / f"handoff-disconnect-before-{scope.run_id}"
        if not before.exists():
            before.touch(exist_ok=False)
            lose_inflight_request(settings, scope, handoff, message_id)
            raise ProtocolFailure("Fixture disconnected during A2A request.")
        task = normal_handoff(settings, scope, handoff, message_id)
        after = directory / f"handoff-disconnect-after-{scope.run_id}"
        if not after.exists():
            after.touch(exist_ok=False)
            raise ProtocolFailure("Fixture lost the A2A acceptance response.")
        return task

    with (
        patch.object(agent, "work", fault),
        patch.object(render, "run_renderer", fault_after_video),
        patch.object(graph, "send_task", fault_handoff),
    ):
        celery_app.worker_main(
            [
                "worker",
                "--concurrency=1",
                "--loglevel=INFO",
                "--beat",
                "--schedule",
                str(directory / "beat"),
                "--without-gossip",
                "--without-mingle",
            ]
        )


def lose_inflight_request(
    settings: Settings, scope: ServiceScope, handoff: Handoff, message_id: UUID
) -> None:
    url = urlsplit(settings.internal_url)
    assert url.hostname is not None and url.port is not None
    token = service_token(settings.internal_secret.get_secret_value(), "orpheus-a2a", scope)
    payload = dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendMessage",
            "params": {
                "message": {
                    "messageId": str(message_id),
                    "role": "ROLE_USER",
                    "parts": [
                        {"mediaType": "application/json", "data": handoff.model_dump(mode="json")}
                    ],
                },
                "configuration": {"returnImmediately": True},
            },
        }
    ).encode()
    headers = (
        "POST /internal/planning/a2a HTTP/1.1\r\n"
        f"Host: {url.netloc}\r\nAuthorization: Bearer {token}\r\n"
        "Content-Type: application/json\r\nA2A-Version: 1.0\r\n"
        f"Content-Length: {len(payload)}\r\n\r\n"
    )
    with create_connection((url.hostname, url.port), timeout=5) as connection:
        connection.sendall(headers.encode() + payload[: len(payload) // 2])


@contextmanager
def account(base: str, name: str) -> Iterator[Client]:
    with Client(base_url=base, timeout=20, trust_env=False) as client:
        response = client.post(
            "/api/auth/sign-up/email",
            json={
                "name": name,
                "email": f"{name}-{uuid4()}@example.com",
                "password": str(uuid4()),
            },
        )
        response.raise_for_status()
        yield client


def start(owner: Client, title: str) -> tuple[str, str]:
    project = owner.post("/projects", json={"title": title})
    project.raise_for_status()
    path = f"/projects/{project.json()['id']}"
    script = owner.post(
        path + "/scripts",
        json={
            "content": "Start with a small step. Choose an experiment to finish today. "
            "Reflect on the results and choose your next step. Small improvements add up."
        },
    )
    script.raise_for_status()
    prepared = owner.post(path + "/preflight", json={"scriptRevisionId": script.json()["id"]})
    prepared.raise_for_status()
    body = {"planId": prepared.json()["planId"], "confirmed": True}
    headers = {"Idempotency-Key": str(uuid4())}

    def submit() -> str:
        response = owner.post(path + "/runs", headers=headers, json=body)
        assert response.status_code == 202, response.status_code
        return str(response.json()["runId"])

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(submit)
        second = executor.submit(submit)
        run_id = first.result()
        assert second.result() == run_id
    return path, run_id


def until[T](probe: Callable[[], T], ready: Callable[[T], bool], seconds: float) -> T:
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        result = probe()
        if ready(result):
            return result
        sleep(0.5)
    raise AssertionError("Fixture acceptance condition timed out.")


def wait_status(owner: Client, uri: str, expected: str, seconds: float) -> None:
    def status() -> str:
        try:
            response = owner.get(uri)
        except TransportError:
            return "checking"
        if response.status_code == 503:
            return "checking"
        response.raise_for_status()
        return str(response.json()["status"])

    def ready(current: str) -> bool:
        if current in ("needs_action", "succeeded", "failed", "cancelled") and current != expected:
            raise AssertionError(f"Unexpected terminal run state {current}.")
        return current == expected

    until(status, ready, seconds)


def run_checks(factory: sessionmaker[Session], output: Path, base: str, redis_url: str) -> None:
    broker = create_celery(redis_url)
    with account(base, "owner") as owner, account(base, "viewer") as viewer:
        project, run_text = start(owner, RENDER_PREFIX)
        run_id = UUID(run_text)
        uri = f"/runs/{run_id}"
        broker.send_task(RUN_TASK_NAME, kwargs={"payload": {"run_id": run_text}})
        assert viewer.get(uri).status_code == 404
        assert viewer.get(uri + "/events").status_code == 404
        with owner.stream("GET", uri + "/events") as stream:
            stream.raise_for_status()
            first_event = next(line for line in stream.iter_lines() if line.startswith("id: "))
        first_seq = int(first_event.removeprefix("id: "))
        wait_status(owner, uri, "needs_action", seconds=180)
        assert (output / f"worker-killed-{run_id}").is_file()
        assert (output / f"handoff-disconnect-before-{run_id}").is_file()
        assert (output / f"handoff-disconnect-after-{run_id}").is_file()
        with factory() as database:
            saved_scene = database.scalar(
                select(ProductionScene).where(
                    ProductionScene.run_id == run_id, ProductionScene.ordinal == 0
                )
            )
            assert saved_scene is not None and saved_scene.spec_checksum
            first_scene_id, first_checksum = saved_scene.id, saved_scene.spec_checksum

        answer = owner.post(uri + "/resume")
        assert answer.status_code == 202, answer.status_code
        wait_status(owner, uri, "succeeded", seconds=500)
        detail = owner.get(project + "/runs/latest").json()
        assert detail["runId"] == run_text and detail["progress"] == 100
        download = "/assets/" + detail["assetId"] + "/download"
        assert viewer.get(download).status_code == 404
        response = owner.get(download)
        response.raise_for_status()
        asset = response.content
        render_marker = output / f"renderer-killed-{run_id}"
        assert render_marker.is_file()
        with factory() as database:
            stored = database.scalar(select(RenderAsset).where(RenderAsset.run_id == run_id))
            assert stored is not None and stored.duration_frames == 900
            assert stored.checksum == sha256(asset).hexdigest()
            stored_path = (
                Path(settings.storage_fixture_dir) / sha256(stored.object_key.encode()).hexdigest()
            )
            assert stored_path.stat().st_mtime_ns == int(render_marker.read_text(encoding="utf-8"))
            scene = database.get(ProductionScene, first_scene_id)
            assert scene is not None and scene.spec_checksum == first_checksum
            agent_jobs = database.scalars(
                select(AgentTask)
                .join(RunJob, RunJob.id == AgentTask.operation_id)
                .where(RunJob.scene_id == first_scene_id)
            ).all()
            assert len(agent_jobs) == 1 and agent_jobs[0].attempt == 2
            invocations = database.scalars(
                select(ToolInvocation).where(ToolInvocation.run_id == run_id)
            ).all()
            assert len(invocations) == 3
            plan_inbox = database.scalars(
                select(AgentInbox)
                .join(AgentTask, AgentTask.id == AgentInbox.task_id)
                .where(AgentTask.run_id == run_id, AgentTask.skill == "plan_scenes")
            ).all()
            assert len(plan_inbox) == 1
            rows = database.scalars(
                select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
            ).all()
            assert [row.seq for row in rows] == list(range(1, len(rows) + 1))
            assert sum(row.type == "scene.completed" for row in rows) == 2
        replay = owner.get(uri + "/events", headers={"Last-Event-ID": str(first_seq)})
        replay.raise_for_status()
        assert f"id: {first_seq}\n" not in replay.text and "event: run.completed" in replay.text
        (output / "verified.mp4").write_bytes(asset)
        print("Restart, duplicate work, failed scene resume, SSE replay and private render passed.")

        _, corrupt_id = start(owner, CORRUPT_PREFIX)
        corrupt_uri = f"/runs/{corrupt_id}"
        wait_status(owner, corrupt_uri, "needs_action", seconds=90)
        assert owner.get(corrupt_uri).json()["errorCode"] == "render_quality_failed"
        with factory() as database:
            invalid_run = database.get(ProductionRun, UUID(corrupt_id))
            assert invalid_run is not None
            assert (
                database.scalar(select(RenderAsset.id).where(RenderAsset.run_id == invalid_run.id))
                is None
            )
            job = database.scalar(
                select(RunJob).where(
                    RunJob.run_id == invalid_run.id,
                    RunJob.kind == "render",
                )
            )
            assert job is not None
            key = render.output_key(invalid_run.project_id, invalid_run.id, job.input_hash)
            assert not (
                Path(settings.storage_fixture_dir) / sha256(key.encode()).hexdigest()
            ).exists()
        assert owner.post(corrupt_uri + "/cancel").status_code == 202
        print("Invalid MP4 failed real QC, never published an asset, and its orphan was removed.")

        _, cancel_text = start(owner, CANCEL_PREFIX)
        cancel_id = UUID(cancel_text)

        def agent_running() -> bool:
            with factory() as database:
                task = database.scalar(select(AgentTask).where(AgentTask.run_id == cancel_id))
                return task is not None and task.status == "working"

        until(agent_running, bool, seconds=60)
        cancel_uri = f"/runs/{cancel_text}"
        assert owner.post(cancel_uri + "/cancel").status_code == 202
        wait_status(owner, cancel_uri, "cancelled", seconds=60)
        with factory() as database:
            assert (
                database.scalar(select(RenderAsset.id).where(RenderAsset.run_id == cancel_id))
                is None
            )
            jobs = database.scalars(select(RunJob).where(RunJob.run_id == cancel_id)).all()
            assert [job.kind for job in jobs] == ["plan_scenes"]
            usage = database.get(UsageLedger, jobs[0].operation_key)
            assert usage is not None and usage.status == "released"
            assert usage.reserved_microusd == 0
        print("Cancellation prevented new scene and render work.")


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--fault-worker", action="store_true")
    args = parser.parse_args()
    base = environ.get("ORPHEUS_INTERNAL_URL", "")
    if (
        not settings.fixture_enabled
        or urlsplit(base).hostname not in ("127.0.0.1", "localhost", "::1")
        or environ.get("M2_SMOKE_DATABASE_URL") != settings.database_url
        or environ.get("M2_SMOKE_REDIS_URL") != settings.redis_url
        or not args.evidence.is_dir()
    ):
        parser.error(
            "Use a configured disposable loopback fixture and an existing evidence directory."
        )
    if args.fault_worker:
        fault_worker(args.evidence)
        return
    engine = create_engine(settings.database_url)
    try:
        run_checks(create_session_factory(engine), args.evidence, base, settings.redis_url)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
