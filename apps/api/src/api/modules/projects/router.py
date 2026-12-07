from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from repo_ai.discovery import ScriptDraft, ScriptGenerationInput, ScriptProvenance, TopicSelection
from repo_db.models import DiscoveryOperation, Project, utc_now

from api.dependencies import CurrentAuthDependency, DatabaseDependency
from api.modules.projects.schemas import (
    AssetResponse,
    ProjectCreate,
    ProjectDetail,
    ProjectResponse,
    ProjectUpdate,
    ScriptCreate,
    ScriptResponse,
)
from api.modules.projects.service import (
    create_revision,
    latest_script,
    owned_projects,
    project_assets,
)

router = APIRouter(prefix="/projects", tags=["projects"])


def get_project(
    project_id: UUID, database: DatabaseDependency, auth: CurrentAuthDependency
) -> Project:
    project = database.scalar(owned_projects(auth.user.id).where(Project.id == project_id))
    if project is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    return project


ProjectDependency = Annotated[Project, Depends(get_project)]


@router.get("")
def list_projects(
    database: DatabaseDependency, auth: CurrentAuthDependency
) -> list[ProjectResponse]:
    projects = database.scalars(owned_projects(auth.user.id).order_by(Project.created_at.desc()))
    return [ProjectResponse.model_validate(project, from_attributes=True) for project in projects]


@router.post("", status_code=201)
def create_project(
    body: ProjectCreate, database: DatabaseDependency, auth: CurrentAuthDependency
) -> ProjectResponse:
    project = Project(owner_id=auth.user.id, title=body.title)
    database.add(project)
    database.commit()
    return ProjectResponse.model_validate(project, from_attributes=True)


@router.get("/{project_id}")
def read_project(project: ProjectDependency, database: DatabaseDependency) -> ProjectDetail:
    script = latest_script(database, project.id)
    return ProjectDetail(
        **ProjectResponse.model_validate(project, from_attributes=True).model_dump(),
        script=ScriptResponse.model_validate(script, from_attributes=True) if script else None,
        selected_topic=(
            TopicSelection.model_validate(project.selected_topic)
            if project.selected_topic
            else None
        ),
        assets=[
            AssetResponse.model_validate(asset, from_attributes=True)
            for asset in project_assets(database, project.id)
        ],
    )


@router.patch("/{project_id}")
def update_project(
    body: ProjectUpdate, project: ProjectDependency, database: DatabaseDependency
) -> ProjectResponse:
    for name, value in body.model_dump(exclude_unset=True).items():
        setattr(project, name, value)
    database.commit()
    return ProjectResponse.model_validate(project, from_attributes=True)


@router.delete("/{project_id}", status_code=204)
def delete_project(project: ProjectDependency, database: DatabaseDependency) -> Response:
    project.deleted_at = utc_now()
    database.commit()
    return Response(status_code=204)


@router.post("/{project_id}/scripts", status_code=201)
def save_script(
    project_id: UUID, body: ScriptCreate, database: DatabaseDependency, auth: CurrentAuthDependency
) -> ScriptResponse:
    project = database.scalar(
        owned_projects(auth.user.id).where(Project.id == project_id).with_for_update()
    )
    if project is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    provenance = None
    if body.generation_operation_id is not None:
        generation = database.get(DiscoveryOperation, body.generation_operation_id)
        if (
            generation is None
            or generation.project_id != project.id
            or generation.kind != "script"
            or generation.status != "succeeded"
        ):
            raise HTTPException(404, detail="script_generation_not_found")
        request = ScriptGenerationInput.model_validate(generation.request)
        if (
            request.topic.model_dump(mode="json") != project.selected_topic
            or request.language != project.language
            or request.duration_seconds != project.duration_seconds
        ):
            raise HTTPException(409, detail="stale_script_draft")
        draft = ScriptDraft.model_validate(generation.result)
        provenance = ScriptProvenance(
            generation_operation_id=generation.id,
            draft=draft,
            edited=draft.text() != body.content,
        ).model_dump(mode="json")
    revision = create_revision(database, project, body.content, provenance)
    return ScriptResponse.model_validate(revision, from_attributes=True)
