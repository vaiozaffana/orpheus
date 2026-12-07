from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LivePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    planning_connection_id: UUID
    planning_revision: int = Field(ge=1)
    execution_connection_id: UUID
    execution_revision: int = Field(ge=1)
    max_planning_tokens: int = Field(ge=2048, le=32768)
    max_harness_calls: int = Field(ge=1, le=32)
    max_harness_seconds: int = Field(ge=10, le=900)
