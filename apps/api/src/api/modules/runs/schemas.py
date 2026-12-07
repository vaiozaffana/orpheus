from datetime import datetime
from decimal import Decimal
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
    animation_mode: Literal["motion_graphics", "illustrated", "generative"] = "motion_graphics"
    narration_asset_id: UUID | None = None
    planning_connection_id: UUID | None = None
    execution_connection_id: UUID | None = None
    budget_limit_usd: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=2)
    max_planning_tokens: int = Field(default=8192, strict=True, ge=2048, le=32768)
    max_harness_calls: int = Field(default=16, strict=True, ge=1, le=32)
    max_harness_seconds: int = Field(default=600, strict=True, ge=10, le=900)
    acknowledge_provider_usage: bool = Field(default=False, strict=True)


class PreflightResponse(ApiModel):
    plan_id: UUID
    status: Literal["ready"] = "ready"
    mode: Literal["motion_graphics"] = "motion_graphics"
    payment_source: Literal["demo", "byok_and_codex_subscription"] = "demo"
    narration: Literal["captions_only", "uploaded"] = "captions_only"
    estimate_usd: dict[Literal["min", "max"], str] | None = None
    warnings: list[str] = Field(default_factory=list)
    max_planning_tokens: int | None = None
    max_harness_calls: int | None = None
    max_harness_seconds: int | None = None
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
