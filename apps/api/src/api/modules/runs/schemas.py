from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from api.schemas import ApiModel

RunStatus = Literal[
    "queued", "running", "cancelling", "succeeded", "failed", "cancelled", "needs_action"
]
RunStage = Literal["planning", "narration", "scenes", "rendering", "qc"]


class PreflightInput(ApiModel):
    model_config = ConfigDict(extra="forbid")

    script_revision_id: UUID


class PreflightResponse(ApiModel):
    plan_id: UUID
    status: Literal["ready"] = "ready"
    mode: Literal["motion_graphics"] = "motion_graphics"
    payment_source: Literal["demo"] = "demo"
    narration: Literal["captions_only"] = "captions_only"
    expires_at: datetime


class StartRun(ApiModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: UUID
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def require_confirmation(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("The frozen plan must be explicitly confirmed.")
        return True


class RunAccepted(ApiModel):
    run_id: UUID
    status: RunStatus


class RunResponse(RunAccepted):
    project_id: UUID
    stage: RunStage | None
    progress: int = Field(ge=0, le=100)
    last_event_seq: int = Field(ge=0)
    asset_id: UUID | None
    error_code: str | None
    can_resume: bool


class RunEventResponse(ApiModel):
    schema_version: Literal[1] = 1
    seq: int = Field(ge=1)
    type: str
    payload: dict[str, object]
    created_at: datetime
