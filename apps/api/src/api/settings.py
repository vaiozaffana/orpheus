from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import BeforeValidator, Field, SecretStr, field_validator, model_validator
from pydantic_settings import NoDecode, SettingsConfigDict
from repo_ai.config import AiSettings


def split_origins(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",")]
    return value


class Settings(AiSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    node_env: Literal["development", "test", "production"] = Field(
        default="development", alias="NODE_ENV"
    )
    api_port: int = Field(default=8000, ge=1, le=65535, alias="API_PORT")
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:15432/monorepo_template",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:16379/0", alias="REDIS_URL")
    client_origins: Annotated[list[str], NoDecode, BeforeValidator(split_origins)] = Field(
        default_factory=lambda: ["http://localhost:3000"], alias="CLIENT_ORIGINS"
    )
    session_cookie_secure: bool | None = Field(default=None, alias="SESSION_COOKIE_SECURE")
    demo_mode: bool = Field(default=False, alias="DEMO_MODE")
    storage_backend: Literal["fixture", "r2"] = Field(default="fixture", alias="STORAGE_BACKEND")
    storage_fixture_dir: str = Field(default="", alias="STORAGE_FIXTURE_DIR")
    internal_secret: SecretStr = Field(default=SecretStr(""), alias="ORPHEUS_INTERNAL_SECRET")
    internal_url: str = Field(default="http://127.0.0.1:8000", alias="ORPHEUS_INTERNAL_URL")

    @property
    def production_enabled(self) -> bool:
        return self.node_env == "development" or self.pipeline_enabled

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        if urlparse(value).scheme not in {"redis", "rediss"}:
            raise ValueError("REDIS_URL must use redis or rediss.")
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if urlparse(value).scheme not in {"postgresql", "postgresql+psycopg", "sqlite"}:
            raise ValueError("DATABASE_URL must use PostgreSQL or SQLite.")
        return value

    @model_validator(mode="after")
    def validate_runtime(self) -> "Settings":
        if self.demo_mode and self.node_env != "development":
            raise ValueError("DEMO_MODE requires NODE_ENV=development.")
        if self.node_env == "production" and self.session_cookie_secure is False:
            raise ValueError("Production requires secure session cookies.")
        if self.node_env == "production" and self.private_ai_enabled and not self.pipeline_enabled:
            raise ValueError("Private AI requires the private production pipeline.")
        if self.node_env == "production" and self.pipeline_enabled:
            secret = self.internal_secret.get_secret_value()
            if len(secret.encode()) < 32 or len(set(secret)) < 10:
                raise ValueError("Private production requires a generated internal secret.")
            if self.storage_backend != "fixture" or not self.storage_fixture_dir.startswith("/"):
                raise ValueError(
                    "Private production requires an absolute local artifact directory."
                )
        if not self.client_origins:
            raise ValueError("CLIENT_ORIGINS must contain at least one origin.")
        for origin in self.client_origins:
            parsed = urlparse(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path not in {"", "/"}
                or parsed.params
                or parsed.query
                or parsed.fragment
                or origin.endswith("/")
            ):
                raise ValueError("CLIENT_ORIGINS entries must be http(s) origins without paths.")
        return self

    @property
    def secure_cookies(self) -> bool:
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.node_env == "production"
