import base64
import binascii
import json
import os
from typing import Annotated

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BeforeValidator, Field, SecretStr
from pydantic_settings import BaseSettings, NoDecode


def decode_bases(value: object) -> object:
    return json.loads(value) if isinstance(value, str) else value


class AiSettings(BaseSettings):
    pipeline_enabled: bool = Field(default=False, alias="ORPHEUS_PIPELINE_ENABLED")
    private_ai_enabled: bool = Field(default=False, alias="ORPHEUS_PRIVATE_AI_ENABLED")
    private_ai_owner_id: str = Field(default="", alias="ORPHEUS_PRIVATE_AI_OWNER_ID")
    planning_bases: Annotated[list[str], NoDecode, BeforeValidator(decode_bases)] = Field(
        default_factory=list,
        alias="ORPHEUS_PLANNING_BASES",
    )
    planning_key: SecretStr = Field(default=SecretStr(""), alias="ORPHEUS_PLANNING_KEY")
    codex_socket: str = Field(default="", alias="ORPHEUS_CODEX_SOCKET")
    codex_binding: str = Field(default="", alias="ORPHEUS_CODEX_BINDING")
    live_search_enabled: bool = Field(default=False, alias="ORPHEUS_LIVE_SEARCH_ENABLED")
    tavily_api_key: SecretStr = Field(default=SecretStr(""), alias="TAVILY_API_KEY")
    exa_api_key: SecretStr = Field(default=SecretStr(""), alias="EXA_API_KEY")

    def permits_live(self, owner: str) -> bool:
        return self.private_ai_enabled and bool(owner) and owner == self.private_ai_owner_id

    def search_enabled(self, owner: str) -> bool:
        return self.live_search_enabled and self.permits_live(owner)


class AiError(Exception):
    """Only normalized codes cross the application boundary."""


def cipher(settings: AiSettings) -> AESGCM:
    try:
        key = base64.b64decode(settings.planning_key.get_secret_value(), validate=True)
        if len(key) == 32:
            return AESGCM(key)
    except (ValueError, binascii.Error):
        pass
    raise AiError("planning_encryption_unavailable")


def seal(settings: AiSettings, context: bytes, secret: str) -> str:
    nonce = os.urandom(12)
    return base64.b64encode(
        nonce + cipher(settings).encrypt(nonce, secret.encode(), context)
    ).decode("ascii")


def unseal(settings: AiSettings, context: bytes, encrypted: str) -> str:
    try:
        data = base64.b64decode(encrypted, validate=True)
        return cipher(settings).decrypt(data[:12], data[12:], context).decode("utf-8")
    except (ValueError, InvalidTag):
        raise AiError("planning_credentials_unavailable") from None
