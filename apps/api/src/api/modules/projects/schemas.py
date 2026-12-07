from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import ConfigDict, StringConstraints, model_validator
from repo_ai.discovery import ScriptProvenance, TopicSelection
from repo_queue.scene import Template

from api.schemas import ApiModel

Language = Literal["en", "id"]
Duration = Literal[30, 60]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Script = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class ProjectCreate(ApiModel):
    model_config = ConfigDict(extra="forbid")

    title: Title


class ProjectUpdate(ApiModel):
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    template: Template | None = None
    language: Language | None = None
    duration_seconds: Duration | None = None

    @model_validator(mode="after")
    def reject_null_fields(self) -> "ProjectUpdate":
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Project fields cannot be null.")
        return self


class ProjectResponse(ApiModel):
    id: UUID
    title: str
    status: Literal["draft"]
    template: Template
    language: Language
    duration_seconds: Duration
    created_at: datetime
    updated_at: datetime


class ScriptCreate(ApiModel):
    model_config = ConfigDict(extra="forbid")

    content: Script
    generation_operation_id: UUID | None = None


class ScriptResponse(ApiModel):
    id: UUID
    revision: int
    content: str
    input_mode: Literal["manual", "generated"]
    provenance: ScriptProvenance | None = None
    created_at: datetime


class AssetResponse(ApiModel):
    id: UUID
    script_revision_id: UUID
    duration_frames: int
    created_at: datetime


class ProjectDetail(ProjectResponse):
    script: ScriptResponse | None
    assets: list[AssetResponse]
    selected_topic: TopicSelection | None = None
