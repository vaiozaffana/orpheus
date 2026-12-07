import ipaddress
import json
import re
import socket
import ssl
from http.client import HTTPException, HTTPSConnection
from time import monotonic
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from repo_ai.config import AiError, AiSettings

MAX_RESPONSE_BYTES = 256 * 1024
HOST = re.compile(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z0-9]{2,63}")
PATH = re.compile(r"(?:/[a-zA-Z0-9_-][a-zA-Z0-9._~-]*)*/?")
TRANSLATION_PREFIXES = tuple(
    ipaddress.ip_network(prefix)
    for prefix in ("64:ff9b::/96", "64:ff9b:1::/48", "2001::/32", "2002::/16")
)


def approved_base(settings: AiSettings, value: str) -> str:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        valid = (
            parsed.scheme == "https"
            and bool(HOST.fullmatch(host))
            and ".." not in host
            and parsed.netloc.lower() in {host, f"{host}:443"}
            and bool(PATH.fullmatch(parsed.path))
            and not any(char in value for char in "?#\\\t\r\n ")
        )
    except ValueError:
        valid = False
    if not valid:
        raise AiError("planning_endpoint_invalid")
    canonical = f"https://{host}{parsed.path.rstrip('/')}"
    if canonical not in settings.planning_bases:
        raise AiError("planning_endpoint_not_approved")
    return canonical


def public_destination(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_link_local:
        return False
    return not isinstance(ip, ipaddress.IPv6Address) or (
        ip.ipv4_mapped is None
        and "%" not in address
        and all(ip not in prefix for prefix in TRANSLATION_PREFIXES)
    )


class PinnedHTTPSConnection(HTTPSConnection):
    def __init__(self, host: str, address: str, timeout: float) -> None:
        super().__init__(host, timeout=timeout)
        self.address = address

    def connect(self) -> None:
        # Use the inspected address for TCP, and the original hostname for TLS and Host.
        ip = ipaddress.ip_address(self.address)
        family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            sock.settimeout(self.timeout)
            sock.connect((self.address, 443))
            self.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def gateway_request(
    settings: AiSettings,
    base: str,
    key: str,
    path: str,
    payload: dict[str, object] | None = None,
    timeout: float = 15,
) -> dict[str, object] | None:
    parsed = urlsplit(approved_base(settings, base))
    host = parsed.hostname
    assert host is not None
    deadline = monotonic() + timeout
    connection = None
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
        ips = [str(item[4][0]) for item in addresses]
        if not ips or any(not public_destination(ip) for ip in ips):
            raise AiError("planning_endpoint_not_public")
        # A single connection and no redirects keep every credential bound to its approved origin.
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise AiError("planning_timeout")
        # Prefer IPv4 when advertised because private installations may lack IPv6 routing.
        connection = PinnedHTTPSConnection(host, min(ips, key=lambda ip: ":" in ip), remaining)
        connection.request(
            "GET" if payload is None else "POST",
            f"{parsed.path}/{path}",
            body=None if payload is None else json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        with connection.getresponse() as response:
            if response.status == 404 and payload is None:
                return None
            if response.status != 200:
                raise AiError(
                    {
                        400: "planning_incompatible",
                        401: "planning_auth_required",
                        402: "planning_quota_exhausted",
                        403: "planning_permission_denied",
                        429: "planning_quota_exhausted",
                    }.get(response.status, "planning_upstream_unavailable")
                )
            data = bytearray()
            while chunk := response.read1(16384):
                data.extend(chunk)
                if len(data) > MAX_RESPONSE_BYTES:
                    raise AiError("planning_output_invalid")
                if monotonic() >= deadline:
                    raise AiError("planning_timeout")
        result = json.loads(data)
        if not isinstance(result, dict):
            raise AiError("planning_output_invalid")
        return dict(result)
    except TimeoutError:
        raise AiError("planning_timeout") from None
    except (OSError, HTTPException):
        code = "planning_unreachable" if payload is None else "planning_outcome_unknown"
        raise AiError(code) from None
    except (ValueError, RecursionError):
        raise AiError("planning_output_invalid") from None
    finally:
        if connection is not None:
            connection.close()


class ChatUsage(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)


class ChatMessage(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    content: str = Field(min_length=1, max_length=32_768)


class ChatChoice(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    message: ChatMessage
    finish_reason: str


class ChatResult(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    choices: list[ChatChoice] = Field(min_length=1, max_length=1)
    usage: ChatUsage | None = None
