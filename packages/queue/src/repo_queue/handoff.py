from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import jwt
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Role = Literal["graph", "planning", "execution", "research"]
Audience = Literal["orpheus-a2a", "orpheus-mcp"]
Skill = Literal["plan_scenes", "implement_scene"]


class ServiceScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sub: str = Field(min_length=1)
    role: Role
    run_id: UUID
    fence: int = Field(ge=1)
    agent_task_id: UUID | None = None


class Handoff(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    project_id: UUID
    run_id: UUID
    operation_id: UUID
    plan_revision_id: UUID
    scene_id: UUID | None = None
    scene_revision: int | None = Field(default=None, ge=1)
    skill: Skill
    input_artifact_ids: list[UUID] = Field(max_length=16)
    expected_output_schema: Literal["fixture-storyboard-v1", "live-storyboard-v1", "uss-scene-v1"]
    constraints: Literal["captions-only-fixture-v1", "live-v1"]
    deadline_at: AwareDatetime
    budget_reservation_id: str = Field(min_length=1, max_length=160)
    trace_id: UUID


def service_token(secret: str, audience: Audience, scope: ServiceScope) -> str:
    if len(secret.encode()) < 32:
        raise ValueError("The internal service secret must have at least 32 bytes.")
    now = datetime.now(UTC)
    return jwt.encode(
        {
            **scope.model_dump(mode="json"),
            "iss": "orpheus",
            "aud": audience,
            "iat": now,
            "exp": now + timedelta(minutes=1),
        },
        secret,
        algorithm="HS256",
    )


def authenticate_service(secret: str, audience: Audience, bearer: str) -> ServiceScope:
    if len(secret.encode()) < 32 or not bearer.startswith("Bearer ") or len(bearer) > 4_096:
        raise ValueError("Missing or invalid internal credential.")
    try:
        claims = jwt.decode(
            bearer[7:],
            secret,
            algorithms=["HS256"],
            issuer="orpheus",
            audience=audience,
            options={"require": ["sub", "iss", "aud", "iat", "exp"]},
        )
    except jwt.PyJWTError as error:
        raise ValueError("Invalid internal credential.") from error
    return ServiceScope.model_validate(
        {name: claims.get(name) for name in ("sub", "role", "run_id", "fence", "agent_task_id")}
    )
