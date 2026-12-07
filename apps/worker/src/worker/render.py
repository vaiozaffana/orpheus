import json
from hashlib import file_digest, sha256
from os import environ, killpg
from pathlib import Path
from signal import SIGKILL, SIGTERM
from subprocess import PIPE, Popen, TimeoutExpired
from tempfile import TemporaryDirectory
from uuid import UUID

from repo_db.models import (
    NarrationAsset,
    PreflightPlan,
    ProductionRun,
    RenderAsset,
    RunJob,
    UsageLedger,
)
from repo_db.production import append_event, finish_run, require_running
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from worker.settings import Settings

RENDERER = Path(__file__).resolve().parents[4] / "apps" / "renderer"


class RenderFailed(Exception):
    pass


def output_key(project_id: UUID, run_id: UUID, input_hash: str) -> str:
    return f"projects/{project_id}/runs/{run_id}/{input_hash}.mp4"


def run_renderer(
    args: list[str], directory: Path, factory: sessionmaker[Session], run_id: UUID, fence: int
) -> int:
    env = {
        name: environ[name]
        for name in (
            "PATH",
            "HOME",
            "LANG",
            "TMPDIR",
            "ORPHEUS_CHROME_EXECUTABLE",
            "ORPHEUS_FFMPEG",
            "ORPHEUS_FFPROBE",
        )
        if name in environ
    }
    env.update(
        NODE_ENV="development", STORAGE_BACKEND="fixture", STORAGE_FIXTURE_DIR=str(directory)
    )
    seconds = "360" if args[0] == "src/render.ts" else "60"
    # The watchdog remains alive to stop Chromium if the Celery child is killed.
    with Popen(
        ["timeout", "--kill-after=5", seconds, "nice", "-n", "5", "node", *args],
        cwd=RENDERER,
        env=env,
        stdout=PIPE,
        start_new_session=True,
    ) as process:
        try:
            while True:
                try:
                    process.communicate(timeout=3)
                    return process.returncode
                except TimeoutExpired:
                    with factory.begin() as database:
                        require_running(database, run_id, fence)
        finally:
            if process.poll() is None:
                killpg(process.pid, SIGTERM)
                try:
                    process.communicate(timeout=5)
                except TimeoutExpired:
                    killpg(process.pid, SIGKILL)
                    process.communicate()


def render_file(
    factory: sessionmaker[Session], settings: Settings, run_id: UUID, fence: int, job_id: UUID
) -> None:
    directory = Path(settings.storage_fixture_dir)
    if not directory.is_absolute() or directory.is_symlink():
        raise ValueError("Fixture storage requires an absolute directory.")
    with factory.begin() as database:
        run = require_running(database, run_id, fence)
        job = get_job(database, run, job_id)
        if job.result is None:
            raise ValueError("The render manifest is missing.")
        manifest = job.result
        key = output_key(run.project_id, run.id, job.input_hash)
        audio_path = None
        if manifest.get("audio") == "uploaded":
            refs = manifest.get("asset_refs")
            if not isinstance(refs, list) or len(refs) != 1:
                raise ValueError("Invalid narration reference.")
            narration = database.get(NarrationAsset, UUID(refs[0]))
            if narration is None or narration.project_id != run.project_id:
                raise ValueError("The approved narration is unavailable.")
            audio_path = directory / f"narration-{narration.id}"
            if audio_path.is_symlink() or not audio_path.is_file():
                raise ValueError("The approved narration is unavailable.")
            with audio_path.open("rb") as file:
                if file_digest(file, "sha256").hexdigest() != narration.checksum:
                    raise ValueError("The approved narration changed.")
        job.status = "running"
        job.attempt += 1
        job.fence = fence
    frames = manifest.get("duration_frames")
    if type(frames) is not int or frames not in (900, 1800):
        raise ValueError("The render is outside the fixture duration contract.")
    path = directory / sha256(key.encode()).hexdigest()
    if path.is_symlink():
        raise ValueError("Invalid fixture output path.")
    if not path.is_file():
        with TemporaryDirectory(prefix="orpheus-run-") as temporary:
            source = Path(temporary) / "manifest.json"
            source.write_text(json.dumps(manifest), encoding="utf-8")
            args = ["src/render.ts", str(source), key]
            if audio_path:
                args.append(str(audio_path))
            status = run_renderer(args, directory, factory, run_id, fence)
            if status:
                raise RenderFailed("render_timeout" if status in (124, 137) else "render_failed")
    with factory.begin() as database:
        run = require_running(database, run_id, fence)
        if run.stage != "qc":
            run.stage = "qc"
            run.progress = max(run.progress, 94)
            append_event(database, run, "stage.started", stage=run.stage, progress=run.progress)
    verification = ["src/verify.ts", str(path), str(frames)]
    if audio_path:
        verification.append("uploaded")
    if run_renderer(verification, directory, factory, run_id, fence):
        with factory.begin() as database:
            run = require_running(database, run_id, fence)
            if database.scalar(select(RenderAsset.id).where(RenderAsset.run_id == run.id)) is None:
                path.unlink(missing_ok=True)
        raise RenderFailed("render_quality_failed")
    with path.open("rb") as file:
        checksum = file_digest(file, "sha256").hexdigest()

    with factory.begin() as database:
        run = require_running(database, run_id, fence)
        job = get_job(database, run, job_id)
        plan = database.get(PreflightPlan, run.plan_id)
        if plan is None:
            raise ValueError("The approved render plan is missing.")
        stored = database.scalar(select(RenderAsset).where(RenderAsset.run_id == run.id))
        if stored is None:
            database.add(
                RenderAsset(
                    run_id=run.id,
                    project_id=run.project_id,
                    script_revision_id=plan.script_revision_id,
                    object_key=key,
                    checksum=checksum,
                    duration_frames=frames,
                )
            )
        job.status = "succeeded"
        usage = database.get(UsageLedger, job.operation_key)
        if usage is not None:
            usage.status = "settled"
        finish_run(database, run, "succeeded")


def get_job(database: Session, run: ProductionRun, job_id: UUID) -> RunJob:
    job = database.get(RunJob, job_id)
    if job is None or job.run_id != run.id or job.kind != "render":
        raise ValueError("The render operation is unavailable.")
    return job
