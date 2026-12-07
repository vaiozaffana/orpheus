from hashlib import sha256
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from repo_db.models import Project, RenderAsset
from sqlalchemy import select

from api.dependencies import CurrentAuthDependency, DatabaseDependency
from api.modules.projects.service import owned_projects

router = APIRouter(prefix="/assets", tags=["assets"])


def fixture_object_path(directory: str, key: str) -> Path:
    return Path(directory) / sha256(key.encode()).hexdigest()


@router.get("/{asset_id}/download")
def download_asset(
    asset_id: UUID, request: Request, database: DatabaseDependency, auth: CurrentAuthDependency
) -> FileResponse:
    asset = database.scalar(
        select(RenderAsset).where(
            RenderAsset.id == asset_id,
            RenderAsset.project_id.in_(owned_projects(auth.user.id).with_only_columns(Project.id)),
        )
    )
    settings = request.app.state.settings
    if (
        asset is None
        or not settings.storage_fixture_dir
        or (settings.node_env == "production" and not settings.pipeline_enabled)
        or settings.storage_backend != "fixture"
    ):
        raise HTTPException(status_code=404, detail="asset_not_found")
    path = fixture_object_path(settings.storage_fixture_dir, asset.object_key)
    if (
        not path.is_absolute()
        or path.parent.is_symlink()
        or path.is_symlink()
        or not path.is_file()
    ):
        raise HTTPException(status_code=404, detail="asset_not_found")
    return FileResponse(
        path,
        filename=f"orpheus-{asset.id}.mp4",
        media_type="video/mp4",
        headers={"Cache-Control": "private, no-store"},
    )
