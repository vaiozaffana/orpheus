import os
import selectors
import socket
import stat
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from pydantic import BaseModel, ConfigDict, Field

from repo_ai.config import AiError, AiSettings

CODEX_VERSION = "0.173.0"
MAX_MESSAGE = 64 * 1024


class RunnerRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    owner: str = Field(min_length=1, max_length=128)
    binding: str = Field(min_length=1, max_length=100)
    prompt: str | None = Field(default=None, max_length=24_000)
    timeout_seconds: int = Field(default=5, ge=1, le=180)


class RunnerReply(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    error: str | None = Field(default=None, max_length=48, pattern=r"^[a-z_]+$")
    version: str | None = None
    output: str | None = Field(default=None, max_length=32_768)
    needs_replan: bool = False
    tokens_reported: int | None = Field(default=None, ge=0)


def codex_call(
    settings: AiSettings,
    owner: str,
    *,
    prompt: str | None = None,
    timeout: int = 5,
    check_running: Callable[[], None] = lambda: None,
) -> RunnerReply:
    if not settings.permits_live(owner):
        raise AiError("live_unavailable")
    destination = Path(settings.codex_socket)
    if not destination.is_absolute() or not settings.codex_binding:
        raise AiError("codex_unconfigured")
    request = RunnerRequest(
        owner=owner, binding=settings.codex_binding, prompt=prompt, timeout_seconds=timeout
    )
    deadline = monotonic() + timeout + 2
    error = "codex_unavailable"
    try:
        mode = destination.lstat().st_mode
        if not stat.S_ISSOCK(mode) or mode & 0o007 or os.access(destination.parent, os.W_OK):
            raise AiError("codex_isolation_required")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(2)
            connection.connect(str(destination))
            check_running()
            if prompt is not None:
                error = "codex_outcome_unknown"
            data = request.model_dump_json().encode() + b"\n"
            connection.sendall(data)
            with selectors.DefaultSelector() as selector:
                selector.register(connection, selectors.EVENT_READ)
                response = bytearray()
                while monotonic() < deadline:
                    check_running()
                    if not selector.select(timeout=0.5):
                        continue
                    chunk = connection.recv(8192)
                    response.extend(chunk)
                    if len(response) > MAX_MESSAGE:
                        break
                    if response.endswith(b"\n"):
                        return RunnerReply.model_validate_json(response)
                    if not chunk:
                        break
    except (OSError, ValueError):
        raise AiError(error) from None
    raise AiError(error)
