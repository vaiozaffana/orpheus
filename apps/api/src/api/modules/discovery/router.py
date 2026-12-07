from datetime import datetime, timedelta
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from repo_ai.discovery import (
    GenerateScript,
    ResearchResult,
    ScriptDraft,
    ScriptGenerationInput,
    SearchRequest,
    SelectTopic,
    TopicSelection,
)
from repo_ai.search import provider_order
from repo_db.models import Connection, DiscoveryOperation, Project, User, utc_now
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from api.capacity import has_capacity
from api.dependencies import CurrentAuthDependency, DatabaseDependency
from api.modules.connections.router import get_settings
from api.modules.projects.router import ProjectDependency
from api.modules.projects.service import owned_projects
from api.modules.runs.router import require_production
from api.schemas import ApiModel

router = APIRouter(tags=["discovery"])
OperationKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")
]


class OperationView(ApiModel):
    id: UUID
    kind: Literal["research", "script"]
    status: Literal["queued", "running", "succeeded", "failed", "needs_action"]
    error_code: str | None
    created_at: datetime
    result: ResearchResult | ScriptDraft | None

    @classmethod
    def from_operation(cls, operation: DiscoveryOperation) -> "OperationView":
        return cls.model_validate(operation, from_attributes=True)


class DiscoveryView(ApiModel):
    research: OperationView | None
    script: OperationView | None
    providers: list[Literal["tavily", "exa"]]
    live_planning: bool


def operation_query(owner: str) -> Select[DiscoveryOperation]:
    return (
        select(DiscoveryOperation)
        .join(Project)
        .where(Project.owner_id == owner, Project.deleted_at.is_(None))
    )


def get_operation(
    database: Session, owner: str, operation_id: UUID, kind: str
) -> DiscoveryOperation:
    operation = database.scalar(
        operation_query(owner).where(
            DiscoveryOperation.id == operation_id, DiscoveryOperation.kind == kind
        )
    )
    if operation is None:
        raise HTTPException(404, detail="operation_not_found")
    return operation


def lock_project(database: Session, project: Project) -> Project:
    result = database.scalar(
        owned_projects(project.owner_id)
        .where(Project.id == project.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if result is None:
        raise HTTPException(404, detail="project_not_found")
    return result


def find_replay(
    database: Session, project: Project, key: str, fingerprint: str, kind: str
) -> DiscoveryOperation | None:
    row = database.scalar(
        select(DiscoveryOperation).where(
            DiscoveryOperation.project_id == project.id,
            DiscoveryOperation.idempotency_key == key,
        )
    )
    if row is not None and (row.kind != kind or row.request_hash != fingerprint):
        raise HTTPException(409, detail="idempotency_conflict")
    return row


def enqueue(
    database: Session,
    project: Project,
    key: str,
    fingerprint: str,
    kind: str,
    payload: dict[str, object],
    *,
    paid: bool,
) -> OperationView:
    if not has_capacity(database, project.owner_id, run=False, paid=paid):
        raise HTTPException(409, detail="owner_capacity_reached")
    operation = DiscoveryOperation(
        project_id=project.id,
        kind=kind,
        idempotency_key=key,
        request_hash=fingerprint,
        request=payload,
        deadline_at=utc_now() + timedelta(minutes=2),
    )
    database.add(operation)
    database.commit()
    return OperationView.from_operation(operation)


def available_search(request: Request, owner: str) -> list[Literal["tavily", "exa"]]:
    settings = get_settings(request)
    if not settings.search_enabled(owner):
        return []
    providers: list[Literal["tavily", "exa"]] = []
    if settings.tavily_api_key.get_secret_value():
        providers.append("tavily")
    if settings.exa_api_key.get_secret_value():
        providers.append("exa")
    return providers


@router.get("/projects/{project_id}/discovery")
def discovery(
    request: Request, project: ProjectDependency, database: DatabaseDependency
) -> DiscoveryView:
    def latest(kind: str) -> OperationView | None:
        operation = database.scalar(
            operation_query(project.owner_id)
            .where(DiscoveryOperation.project_id == project.id, DiscoveryOperation.kind == kind)
            .order_by(DiscoveryOperation.created_at.desc(), DiscoveryOperation.id.desc())
            .limit(1)
        )
        return OperationView.from_operation(operation) if operation else None

    return DiscoveryView(
        research=latest("research"),
        script=latest("script"),
        providers=available_search(request, project.owner_id),
        live_planning=get_settings(request).permits_live(project.owner_id),
    )


@router.post("/projects/{project_id}/research", status_code=202)
def start_research(
    body: SearchRequest,
    request: Request,
    project: ProjectDependency,
    database: DatabaseDependency,
    key: OperationKey,
) -> OperationView:
    require_production(request)
    database.get(User, project.owner_id, with_for_update=True)
    project = lock_project(database, project)
    fingerprint = sha256(body.model_dump_json().encode()).hexdigest()
    if previous := find_replay(database, project, key, fingerprint, "research"):
        return OperationView.from_operation(previous)
    if body.provider != "fixture" and not any(
        provider in available_search(request, project.owner_id) for provider in provider_order(body)
    ):
        raise HTTPException(409, detail="search_unconfigured")
    return enqueue(
        database,
        project,
        key,
        fingerprint,
        "research",
        body.model_dump(mode="json"),
        paid=body.provider != "fixture",
    )


@router.get("/research/{research_id}")
def read_research(
    research_id: UUID, auth: CurrentAuthDependency, database: DatabaseDependency
) -> OperationView:
    return OperationView.from_operation(
        get_operation(database, auth.user.id, research_id, "research")
    )


@router.put("/projects/{project_id}/topic")
def select_topic(
    body: SelectTopic, project: ProjectDependency, database: DatabaseDependency
) -> TopicSelection:
    project = lock_project(database, project)
    if body.title is not None:
        selected = TopicSelection(title=body.title, origin="manual")
    else:
        assert body.research_id is not None
        operation = get_operation(database, project.owner_id, body.research_id, "research")
        if operation.project_id != project.id or operation.status != "succeeded":
            raise HTTPException(404, detail="topic_not_found")
        research = ResearchResult.model_validate(operation.result)
        topic = next((topic for topic in research.topics if topic.id == body.topic_id), None)
        if topic is None:
            raise HTTPException(404, detail="topic_not_found")
        selected = TopicSelection(
            title=topic.title,
            origin=research.mode,
            research_id=operation.id,
            topic_id=topic.id,
            sources=topic.sources,
        )
    project.selected_topic = selected.model_dump(mode="json")
    database.commit()
    return selected


@router.post("/projects/{project_id}/scripts/generate", status_code=202)
def generate_script(
    body: GenerateScript,
    request: Request,
    project: ProjectDependency,
    database: DatabaseDependency,
    key: OperationKey,
) -> OperationView:
    require_production(request)
    database.get(User, project.owner_id, with_for_update=True)
    project = lock_project(database, project)
    fingerprint = sha256(body.model_dump_json().encode()).hexdigest()
    if previous := find_replay(database, project, key, fingerprint, "script"):
        return OperationView.from_operation(previous)
    if project.selected_topic is None:
        raise HTTPException(409, detail="topic_required")
    binding = None
    if body.planning_connection_id:
        if not body.approve_usage or not get_settings(request).permits_live(project.owner_id):
            raise HTTPException(409, detail="planning_approval_required")
        binding = database.get(Connection, body.planning_connection_id)
        if (
            binding is None
            or binding.owner_id != project.owner_id
            or binding.provider != "openai_compatible"
        ):
            raise HTTPException(404, detail="planning_connection_not_found")
    payload = ScriptGenerationInput.model_validate(
        {
            "topic": project.selected_topic,
            "language": project.language,
            "duration_seconds": project.duration_seconds,
            "planning_connection_id": binding.id if binding else None,
            "planning_revision": binding.revision if binding else None,
            "max_tokens": body.max_tokens,
        }
    )
    return enqueue(
        database,
        project,
        key,
        fingerprint,
        "script",
        payload.model_dump(mode="json"),
        paid=binding is not None,
    )


@router.get("/operations/{operation_id}")
def read_script_operation(
    operation_id: UUID, auth: CurrentAuthDependency, database: DatabaseDependency
) -> OperationView:
    return OperationView.from_operation(
        get_operation(database, auth.user.id, operation_id, "script")
    )
