from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

EXAMPLE_TASK_NAME = "example.process"
RUN_TASK_NAME = "production.run"
DISPATCH_TASK_NAME = "production.dispatch"
AGENT_TASK_NAME = "production.agent"
DISCOVERY_TASK_NAME = "discovery.run"


class RunDelivery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: UUID


class AgentDelivery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID


class DiscoveryDelivery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: UUID


class ExampleJob(BaseModel):
    message: str = Field(min_length=1)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        if not (value := value.strip()):
            raise ValueError("Message is required.")
        return value


class ExampleJobResult(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    processed_at: datetime = Field(
        validation_alias="processedAt", serialization_alias="processedAt"
    )
