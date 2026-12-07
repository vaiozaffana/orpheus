from uuid import UUID

from repo_db.models import Project, RenderAsset, ScriptRevision
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def owned_projects(owner_id: str) -> Select[Project]:
    return select(Project).where(Project.owner_id == owner_id, Project.deleted_at.is_(None))


def latest_script(database: Session, project_id: UUID) -> ScriptRevision | None:
    return database.scalar(
        select(ScriptRevision)
        .where(ScriptRevision.project_id == project_id)
        .order_by(ScriptRevision.revision.desc())
        .limit(1)
    )


def project_assets(database: Session, project_id: UUID) -> list[RenderAsset]:
    return list(
        database.scalars(
            select(RenderAsset)
            .where(RenderAsset.project_id == project_id)
            .order_by(RenderAsset.created_at.desc())
        )
    )


def create_revision(
    database: Session,
    project: Project,
    content: str,
    provenance: dict[str, object] | None = None,
) -> ScriptRevision:
    previous = database.scalar(
        select(func.max(ScriptRevision.revision)).where(ScriptRevision.project_id == project.id)
    )
    revision = ScriptRevision(
        project_id=project.id,
        revision=(previous or 0) + 1,
        content=content,
        provenance=provenance,
        input_mode="generated" if provenance else "manual",
    )
    database.add(revision)
    database.commit()
    return revision
