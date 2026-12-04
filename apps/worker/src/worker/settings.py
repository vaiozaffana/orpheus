from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import SettingsConfigDict
from repo_ai.config import AiSettings


class Settings(AiSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    redis_url: str = Field(default="redis://localhost:16379/0", alias="REDIS_URL")
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:15432/monorepo_template",
        alias="DATABASE_URL",
    )
    storage_fixture_dir: str = Field(default="", alias="STORAGE_FIXTURE_DIR")
    internal_secret: SecretStr = Field(default=SecretStr(""), alias="ORPHEUS_INTERNAL_SECRET")
    internal_url: str = Field(default="http://127.0.0.1:8000", alias="ORPHEUS_INTERNAL_URL")
    node_env: Literal["development", "test", "production"] = Field(
        default="development", alias="NODE_ENV"
    )

    @property
    def production_enabled(self) -> bool:
        return (
            (self.node_env == "development" or self.private_ai_enabled)
            and self.node_env != "test"
            and self.database_url.startswith(("postgresql://", "postgresql+psycopg://"))
            and len(self.internal_secret.get_secret_value().encode()) >= 32
        )

    @property
    def fixture_enabled(self) -> bool:
        return self.node_env == "development" and self.production_enabled

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        if urlparse(value).scheme not in {"redis", "rediss"}:
            raise ValueError("REDIS_URL must use redis or rediss.")
        return value
