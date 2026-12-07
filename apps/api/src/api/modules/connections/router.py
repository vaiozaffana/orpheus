from datetime import datetime
from typing import Annotated, Literal, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import ConfigDict, Field, SecretStr, StringConstraints, field_validator
from repo_ai.codex import codex_call
from repo_ai.config import AiError, seal, unseal
from repo_ai.gateway import approved_base, gateway_request
from repo_db.models import (
    Connection,
    HarnessRegistration,
    PlanningModelRegistration,
    User,
    utc_now,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import CurrentAuthDependency, DatabaseDependency
from api.schemas import ApiModel
from api.settings import Settings

router = APIRouter(prefix="/connections", tags=["connections"])
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
ModelId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
Format = Literal["prompt_json", "json_object", "json_schema"]
TokenField = Literal["max_tokens", "max_completion_tokens"]


class PlanningPatch(ApiModel):
    model_config = ConfigDict(extra="forbid")

    name: Label | None = None
    base_url: str | None = Field(default=None, max_length=500)
    model_id: ModelId | None = None
    api_key: SecretStr | None = Field(default=None, min_length=1, max_length=2048)
    output_format: Format | None = None
    token_limit_field: TokenField | None = None

    @field_validator("api_key")
    @classmethod
    def validate_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value and any(not 32 < ord(char) < 127 for char in value.get_secret_value()):
            raise ValueError("Invalid API key characters.")
        return value


class PlanningCreate(PlanningPatch):
    provider: Literal["openai_compatible"]
    name: Label
    base_url: str = Field(max_length=500)
    model_id: ModelId
    api_key: SecretStr = Field(min_length=1, max_length=2048)


class CodexCreate(ApiModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["codex"]


class ConnectionView(ApiModel):
    id: UUID
    name: str
    provider: Literal["openai_compatible", "codex"]
    revision: int
    base_url: str | None = None
    model_id: str | None = None
    status: str
    version: str | None = None
    verified_at: datetime | None = None
    capabilities: dict[str, object] = Field(default_factory=dict)


class ConnectionAvailability(ApiModel):
    private_ai: bool
    codex_configured: bool


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def error_response(error: AiError) -> HTTPException:
    code = str(error)
    return HTTPException(403 if code == "live_unavailable" else 409, detail={"code": code})


def get_owned(
    database: Session, owner: str, connection_id: UUID, *, lock: bool = False
) -> Connection:
    stmt = select(Connection).where(Connection.id == connection_id, Connection.owner_id == owner)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    connection = database.scalar(stmt)
    if connection is None:
        raise HTTPException(404, detail={"code": "connection_not_found"})
    return connection


def context(connection: Connection) -> bytes:
    return f"{connection.owner_id}:{connection.id}:{connection.base_url}".encode()


def view(database: Session, connection: Connection, settings: Settings) -> ConnectionView:
    extra: dict[str, object]
    enabled = settings.permits_live(connection.owner_id)
    if connection.provider == "codex":
        harness = database.get(HarnessRegistration, connection.id)
        current = enabled and connection.runtime_binding == settings.codex_binding
        extra = {
            "status": harness.status if harness and current else "codex_binding_unavailable",
            "version": harness.version if harness and current else None,
            "verified_at": harness.verified_at if harness and current else None,
            "capabilities": {
                "scene_implementation": True,
                "bounded_scene_repair": True,
                "auth": "chatgpt",
                "cancellation": True,
                "concurrency": 1,
                "usage_reporting": None,
            },
        }
    else:
        model = database.get(PlanningModelRegistration, connection.id)
        extra = {
            "status": model.status if model and enabled else "live_unavailable",
            "verified_at": model.verified_at if model and enabled else None,
            "capabilities": model.capabilities if model else {},
        }
    return ConnectionView.model_validate(
        {
            "id": connection.id,
            "name": connection.name,
            "provider": connection.provider,
            "revision": connection.revision,
            "base_url": connection.base_url,
            "model_id": connection.model_id,
            **extra,
        }
    )


@router.get("/availability")
def availability(request: Request, auth: CurrentAuthDependency) -> ConnectionAvailability:
    settings = get_settings(request)
    enabled = settings.permits_live(auth.user.id)
    return ConnectionAvailability(
        private_ai=enabled,
        codex_configured=enabled and bool(settings.codex_socket and settings.codex_binding),
    )


@router.get("")
def list_connections(
    request: Request,
    auth: CurrentAuthDependency,
    database: DatabaseDependency,
) -> list[ConnectionView]:
    settings = get_settings(request)
    return [
        view(database, item, settings)
        for item in database.scalars(
            select(Connection).where(Connection.owner_id == auth.user.id).order_by(Connection.name)
        )
    ]


@router.post("", status_code=201)
def create(
    body: Annotated[PlanningCreate | CodexCreate, Field(discriminator="provider")],
    request: Request,
    auth: CurrentAuthDependency,
    database: DatabaseDependency,
) -> ConnectionView:
    settings = get_settings(request)
    owner = auth.user.id
    if not settings.permits_live(owner):
        raise error_response(AiError("live_unavailable"))
    try:
        if isinstance(body, CodexCreate):
            if not settings.codex_socket or not settings.codex_binding:
                raise AiError("codex_unconfigured")
            database.get(User, owner, with_for_update=True)
            connection = database.scalar(
                select(Connection).where(
                    Connection.owner_id == owner,
                    Connection.runtime_binding == settings.codex_binding,
                )
            )
            if connection is None:
                connection = Connection(
                    owner_id=owner,
                    name="Private Codex",
                    provider="codex",
                    runtime_binding=settings.codex_binding,
                )
                database.add(connection)
                database.flush()
                database.add(HarnessRegistration(connection_id=connection.id, status="configured"))
        else:
            connection = Connection(
                id=uuid4(),
                owner_id=owner,
                name=body.name,
                provider=body.provider,
                model_id=body.model_id,
                base_url=approved_base(settings, body.base_url),
            )
            connection.credential = seal(
                settings, context(connection), body.api_key.get_secret_value()
            )
            database.add(connection)
            database.flush()
            database.add(
                PlanningModelRegistration(
                    connection_id=connection.id,
                    revision=connection.revision,
                    status="configured",
                    capabilities={
                        "output_format": body.output_format or "prompt_json",
                        "token_limit_field": body.token_limit_field or "max_tokens",
                    },
                )
            )
        database.commit()
    except AiError as error:
        raise error_response(error) from None
    return view(database, connection, settings)


@router.patch("/{connection_id}")
def patch(
    connection_id: UUID,
    body: PlanningPatch,
    request: Request,
    auth: CurrentAuthDependency,
    database: DatabaseDependency,
) -> ConnectionView:
    settings = get_settings(request)
    connection = get_owned(database, auth.user.id, connection_id, lock=True)
    if not settings.permits_live(auth.user.id) or connection.provider != "openai_compatible":
        raise error_response(AiError("live_unavailable"))
    try:
        base = (
            approved_base(settings, body.base_url)
            if body.base_url is not None
            else connection.base_url
        )
        if base != connection.base_url and body.api_key is None:
            raise AiError("planning_key_reentry_required")
        model = database.get(PlanningModelRegistration, connection.id)
        assert model is not None
        if body.name is not None:
            connection.name = body.name
        if body.api_key or body.model_id or body.output_format or body.token_limit_field:
            connection.base_url = base
            if body.api_key is not None:
                connection.credential = seal(
                    settings, context(connection), body.api_key.get_secret_value()
                )
            if body.model_id is not None:
                connection.model_id = body.model_id
            connection.revision += 1
            model.revision = connection.revision
            model.status = "configured"
            model.verified_at = None
            model.capabilities = {
                "output_format": body.output_format or model.capabilities["output_format"],
                "token_limit_field": body.token_limit_field
                or model.capabilities["token_limit_field"],
            }
        database.commit()
    except AiError as error:
        raise error_response(error) from None
    return view(database, connection, settings)


def discover(settings: Settings, connection: Connection) -> list[str] | None:
    if not settings.permits_live(connection.owner_id):
        raise AiError("live_unavailable")
    if not connection.base_url or not connection.credential:
        raise AiError("planning_credentials_unavailable")
    secret = unseal(settings, context(connection), connection.credential)
    result = gateway_request(settings, connection.base_url, secret, "models", timeout=5)
    if result is None:
        return None
    entries = result.get("data")
    if not isinstance(entries, list):
        raise AiError("planning_output_invalid")
    return list(
        dict.fromkeys(
            entry["id"]
            for entry in entries[:200]
            if isinstance(entry, dict)
            and isinstance(entry.get("id"), str)
            and 0 < len(entry["id"]) <= 180
            and secret not in entry["id"]
        )
    )


@router.get("/{connection_id}/models")
def models(
    connection_id: UUID,
    request: Request,
    auth: CurrentAuthDependency,
    database: DatabaseDependency,
) -> list[str] | None:
    connection = get_owned(database, auth.user.id, connection_id)
    try:
        return discover(get_settings(request), connection)
    except AiError as error:
        raise error_response(error) from None


@router.get("/{connection_id}/capabilities")
def capabilities(
    connection_id: UUID,
    request: Request,
    auth: CurrentAuthDependency,
    database: DatabaseDependency,
) -> ConnectionView:
    return view(database, get_owned(database, auth.user.id, connection_id), get_settings(request))


@router.post("/{connection_id}/probe")
def probe(
    connection_id: UUID,
    request: Request,
    auth: CurrentAuthDependency,
    database: DatabaseDependency,
) -> ConnectionView:
    settings = get_settings(request)
    connection = get_owned(database, auth.user.id, connection_id)
    if not settings.permits_live(auth.user.id):
        raise error_response(AiError("live_unavailable"))
    expected = connection.revision
    try:
        if connection.provider == "codex":
            if connection.runtime_binding != settings.codex_binding:
                raise AiError("codex_binding_unavailable")
            reply = codex_call(settings, auth.user.id)
            update = database.get(HarnessRegistration, connection.id)
            assert update is not None
            update.status = reply.error or "ready"
            update.version = reply.version
            update.verified_at = utc_now()
        else:
            found = discover(settings, connection)
            current = get_owned(database, auth.user.id, connection_id, lock=True)
            if current.revision != expected:
                raise AiError("stale_connection")
            registration = database.get(PlanningModelRegistration, connection.id)
            assert registration is not None
            if registration.status != "generation_verified":
                registration.status = "reachable" if found is not None else "configured"
            registration.capabilities = {
                **registration.capabilities,
                "model_discovery": found is not None,
            }
            registration.verified_at = utc_now()
        database.commit()
    except AiError as error:
        raise error_response(error) from None
    return view(database, connection, settings)


@router.delete("/{connection_id}", status_code=204)
def disconnect(
    connection_id: UUID,
    auth: CurrentAuthDependency,
    database: DatabaseDependency,
) -> Response:
    database.delete(get_owned(database, auth.user.id, connection_id, lock=True))
    database.commit()
    return Response(status_code=204)
