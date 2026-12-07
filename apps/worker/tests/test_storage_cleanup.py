from datetime import timedelta
from os import utime
from pathlib import Path
from time import time
from uuid import uuid4

import pytest
from repo_db import Base, create_engine, create_session_factory
from repo_db.models import NarrationAsset, Project, User, utc_now

from worker.storage_cleanup import cleanup


def test_cleanup_preserves_owned_and_recent_artifacts(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    root.mkdir(mode=0o700)
    outside = tmp_path / "private.txt"
    outside.write_text("outside")
    linked = root / f"narration-{uuid4()}"
    linked.symlink_to(outside)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with create_session_factory(engine).begin() as database:
        user = User(id="fixture", name="User", email="fixture@example.com")
        database.add(user)
        database.flush()
        deleted = Project(
            owner_id=user.id, title="Deleted", deleted_at=utc_now() - timedelta(days=8)
        )
        active = Project(owner_id=user.id, title="Active")
        database.add_all((deleted, active))
        database.flush()
        attached = [
            NarrationAsset(project_id=p.id, duration_frames=900, language="en", checksum="a" * 64)
            for p in (deleted, active)
        ]
        database.add_all(attached)
        database.flush()
        old_deleted, old_owned = [root / f"narration-{asset.id}" for asset in attached]
        old_orphan = root / f"narration-{uuid4()}"
        recent = root / f"narration-{uuid4()}"
        partial = root / "write-abc123"
        partial.mkdir()
        aged = time() - 8 * 86400
        for file in (old_deleted, old_owned, old_orphan, recent, partial / "object"):
            file.write_bytes(b"test fixture")
            if file != recent:
                utime(file, (aged, aged))
        utime(partial, (aged, aged))
        expected = {"deleted_narration": 1, "unattached_narration": 1, "temporary_write": 1}
        assert cleanup(database, root, age_seconds=7 * 86400, apply=False) == expected
        assert all(path.exists() for path in (old_deleted, old_orphan, partial))
        assert cleanup(database, root, age_seconds=7 * 86400, apply=True) == expected
        assert not any(path.exists() for path in (old_deleted, old_orphan, partial))
        assert old_owned.exists() and recent.exists() and linked.is_symlink() and outside.exists()
        assert cleanup(database, root, age_seconds=7 * 86400, apply=True) == {}
        with pytest.raises(ValueError):
            cleanup(database, root, age_seconds=0, apply=True)
    engine.dispose()
