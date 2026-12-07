import re
from argparse import ArgumentParser
from collections.abc import Iterator
from datetime import timedelta
from hashlib import sha256
from os import geteuid
from pathlib import Path
from time import time
from uuid import UUID

from repo_db import create_engine, create_session_factory
from repo_db.models import NarrationAsset, ProductionRun, Project, RenderAsset, RunJob, utc_now
from sqlalchemy import select
from sqlalchemy.orm import Session

from worker.render import output_key
from worker.settings import Settings


def eligible_files(database: Session, root: Path, age_seconds: int) -> Iterator[tuple[Path, str]]:
    cutoff = utc_now() - timedelta(seconds=age_seconds)
    deleted = Project.deleted_at <= cutoff
    render_keys = database.scalars(select(RenderAsset.object_key).join(Project).where(deleted))
    for key in render_keys:
        yield root / sha256(key.encode()).hexdigest(), "deleted_render"

    narration_ids = database.scalars(select(NarrationAsset.id).join(Project).where(deleted))
    for asset_id in narration_ids:
        yield root / f"narration-{asset_id}", "deleted_narration"

    abandoned = database.execute(
        select(ProductionRun.project_id, ProductionRun.id, RunJob.input_hash)
        .join(RunJob)
        .outerjoin(RenderAsset, RenderAsset.run_id == ProductionRun.id)
        .where(
            ProductionRun.status.in_(("failed", "cancelled")),
            ProductionRun.deadline_at <= cutoff,
            RunJob.kind == "render",
            RenderAsset.id.is_(None),
        )
    )
    for project_id, run_id, input_hash in abandoned:
        yield (
            root / sha256(output_key(project_id, run_id, input_hash).encode()).hexdigest(),
            "abandoned_render",
        )

    cutoff_epoch = time() - age_seconds
    for item in root.iterdir():
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if info.st_mtime > cutoff_epoch or info.st_uid != geteuid() or item.is_symlink():
            continue
        if item.name.startswith("narration-") and item.is_file():
            try:
                asset_id = UUID(item.name.removeprefix("narration-"))
            except ValueError:
                continue
            if (
                item.name == f"narration-{asset_id}"
                and database.get(NarrationAsset, asset_id) is None
            ):
                yield item, "unattached_narration"
        elif item.is_dir() and re.fullmatch(r"write-[A-Za-z0-9]{6}", item.name):
            entries = list(item.iterdir())
            if not entries or (
                len(entries) == 1
                and entries[0].name == "object"
                and not entries[0].is_symlink()
                and entries[0].is_file()
                and entries[0].lstat().st_mtime <= cutoff_epoch
            ):
                yield item, "temporary_write"


def cleanup(database: Session, root: Path, *, age_seconds: int, apply: bool) -> dict[str, int]:
    if not root.is_absolute() or root.resolve() != root or root == Path("/") or not root.is_dir():
        raise ValueError("Use the dedicated absolute artifact directory without symlinks.")
    info = root.stat()
    if info.st_uid != geteuid() or info.st_mode & 0o077 or age_seconds < 86400:
        raise ValueError("Artifact storage must be private and the grace period at least 24 hours.")
    counts: dict[str, int] = {}
    for path, reason in eligible_files(database, root, age_seconds):
        if path.parent != root or path.is_symlink() or not path.exists():
            continue
        if path.lstat().st_uid != geteuid():
            continue
        if reason == "temporary_write":
            if apply:
                (path / "object").unlink(missing_ok=True)
                path.rmdir()
        elif path.is_file():
            if apply:
                path.unlink(missing_ok=True)
        else:
            continue
        counts[reason] = counts.get(reason, 0) + 1
    return counts


def main() -> None:
    parser = ArgumentParser(description="Reconcile private local Orpheus artifacts.")
    parser.add_argument("--apply", action="store_true", help="Remove eligible files after preview.")
    parser.add_argument("--grace-days", type=int, default=7, choices=range(1, 91))
    args = parser.parse_args()
    settings = Settings()
    engine = create_engine(settings.database_url)
    try:
        with create_session_factory(engine)() as database:
            counts = cleanup(
                database,
                Path(settings.storage_fixture_dir),
                age_seconds=args.grace_days * 86400,
                apply=args.apply,
            )
        label = "Removed" if args.apply else "Eligible"
        print(f"{label} artifact counts {counts}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
