from argparse import ArgumentParser
from os import environ
from pathlib import Path
from subprocess import PIPE, run
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from repo_db import create_engine, create_session_factory
from repo_db.models import Project, RenderAsset
from repo_queue.fixture import plan_scenes, render_scene, subtitle_cue
from sqlalchemy import select

from api.modules.projects.assets import fixture_object_path
from api.modules.projects.scene import SceneManifest
from api.modules.projects.service import latest_script
from api.settings import Settings

RENDERER = Path(__file__).resolve().parents[3] / "apps" / "renderer"


class RenderResult(BaseModel):
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")
    duration_frames: Literal[900, 1800] = Field(validation_alias="durationFrames")


def make_manifest(project: Project, content: str) -> SceneManifest:
    total = project.duration_seconds * 30
    intents = plan_scenes(content, total)
    return SceneManifest.model_validate(
        {
            "schema_version": 1,
            "template_version": 1,
            "template": project.template,
            "width": 720,
            "height": 1280,
            "fps": 30,
            "duration_frames": total,
            "codec": "h264",
            "audio": "captions_only",
            "asset_refs": [],
            "scenes": [render_scene(intent) for intent in intents],
            "subtitle_cues": [subtitle_cue(intent) for intent in intents],
        }
    )


def main() -> None:
    parser = ArgumentParser(
        description="Render a saved local project script and attach a private MP4."
    )
    parser.add_argument("project_id", type=UUID)
    project_id = parser.parse_args().project_id
    settings = Settings()
    directory = Path(settings.storage_fixture_dir)
    if (
        settings.node_env != "development"
        or settings.storage_backend != "fixture"
        or not directory.is_absolute()
    ):
        parser.error("Use development, fixture storage and an absolute STORAGE_FIXTURE_DIR.")

    engine = create_engine(settings.database_url)
    try:
        sessions = create_session_factory(engine)
        with sessions() as database:
            project = database.get(Project, project_id)
            if project is None or project.deleted_at is not None:
                parser.error("Project not found.")
            script = latest_script(database, project_id)
            if script is None:
                parser.error("Save a manual script revision before rendering.")
            manifest = make_manifest(project, script.content)
            script_id = script.id

        asset_id = uuid4()
        key = f"projects/{project_id}/renders/{asset_id}.mp4"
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
        with TemporaryDirectory(prefix="orpheus-manifest-") as temp:
            path = Path(temp) / "scene.json"
            path.write_text(manifest.model_dump_json(exclude_none=True), encoding="utf-8")
            child = run(
                ["node", "src/render.ts", str(path), key],
                cwd=RENDERER,
                env=env,
                check=True,
                stdout=PIPE,
                text=True,
                timeout=450,
            )
        result = RenderResult.model_validate_json(child.stdout.strip().splitlines()[-1])
        object_path = fixture_object_path(str(directory), key)
        if result.duration_frames != manifest.duration_frames or not object_path.is_file():
            raise RuntimeError("Renderer result did not match the private artifact.")

        with sessions() as database:
            project = database.scalar(
                select(Project).where(Project.id == project_id).with_for_update()
            )
            if project is None or project.deleted_at is not None:
                object_path.unlink(missing_ok=True)
                parser.error("The project was removed during rendering.")
            database.add(
                RenderAsset(
                    id=asset_id,
                    project_id=project_id,
                    script_revision_id=script_id,
                    object_key=key,
                    checksum=result.checksum,
                    duration_frames=result.duration_frames,
                )
            )
            database.commit()
        print(asset_id)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
