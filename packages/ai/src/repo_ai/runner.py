"""The private runner has no Orpheus credentials, repository or provider API keys."""

import json
import os
import signal
import socket
import socketserver
import subprocess
from collections.abc import Callable
from pathlib import Path
from select import select
from tempfile import TemporaryDirectory
from time import monotonic
from typing import BinaryIO

from repo_ai.codex import CODEX_VERSION, MAX_MESSAGE, RunnerReply, RunnerRequest
from repo_ai.config import AiError

RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "scene_json": {"type": "string"},
        "needs_replan": {"type": "boolean"},
    },
    "required": ["scene_json", "needs_replan"],
    "additionalProperties": False,
}
FEATURES_OFF = (
    "shell_tool",
    "unified_exec",
    "apps",
    "plugins",
    "remote_plugin",
    "code_mode",
    "tool_suggest",
    "skill_mcp_dependency_install",
    "skill_search",
    "view_image",
    "unbounded_connection_retries",
)
CLI_CONFIG = (
    "-c",
    'forced_login_method="chatgpt"',
    "-c",
    'cli_auth_credentials_store="file"',
    "-c",
    'approval_policy="never"',
    "-c",
    'web_search="disabled"',
    "-c",
    "project_doc_max_bytes=0",
    "-c",
    "mcp_servers={}",
)


def execute_cli(
    executable: str,
    env: dict[str, str],
    request: RunnerRequest,
    connected: Callable[[], bool],
) -> RunnerReply:
    with TemporaryDirectory(prefix="codex-scene-") as scratch:
        root = Path(scratch)
        try:
            version = subprocess.run(
                [executable, "--version"],
                cwd=root,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                timeout=3,
                check=True,
            ).stdout.strip()
            if version != f"codex-cli {CODEX_VERSION}".encode():
                return RunnerReply(error="codex_version_unsupported")
            status = subprocess.run(
                [executable, *CLI_CONFIG, "login", "status"],
                cwd=root,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
            if status.returncode or b"Logged in using ChatGPT" not in status.stdout:
                return RunnerReply(error="codex_auth_required", version=CODEX_VERSION)
        except (OSError, subprocess.SubprocessError):
            return RunnerReply(error="codex_unavailable")
        if request.prompt is None:
            return RunnerReply(version=CODEX_VERSION)

        schema = root / "response.schema.json"
        output = root / "response.json"
        schema.write_text(json.dumps(RESULT_SCHEMA))
        flags = [arg for feature in FEATURES_OFF for arg in ("--disable", feature)]
        args = [
            executable,
            "exec",
            *CLI_CONFIG,
            *flags,
            "--strict-config",
            "--ignore-user-config",
            "--ignore-rules",
            "--skip-git-repo-check",
            "--ephemeral",
            "--sandbox",
            "read-only",
            "--output-schema",
            str(schema),
            "-o",
            str(output),
            "--json",
            "-",
        ]
        deadline = monotonic() + request.timeout_seconds
        if not connected():
            return RunnerReply(error="codex_outcome_unknown")
        with (
            (root / "events").open("w+b") as events,
            subprocess.Popen(
                args,
                cwd=root,
                env=env,
                stdin=subprocess.PIPE,
                stdout=events,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            ) as process,
        ):
            prompt: bytes | None = request.prompt.encode()
            try:
                while connected() and monotonic() < deadline:
                    try:
                        process.communicate(input=prompt, timeout=0.25)
                        break
                    except subprocess.TimeoutExpired:
                        prompt = None
                else:
                    return RunnerReply(error="codex_outcome_unknown")
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
            if process.returncode:
                events.seek(0)
                return RunnerReply(error=normalize_events(events.read(MAX_MESSAGE)))
            if not output.is_file() or output.stat().st_size > MAX_MESSAGE:
                return RunnerReply(error="codex_output_invalid")
            try:
                result = json.loads(output.read_bytes())
                if set(result) != {"scene_json", "needs_replan"}:
                    raise ValueError
                return RunnerReply(
                    output=result["scene_json"],
                    needs_replan=result["needs_replan"],
                    tokens_reported=completed_tokens(events),
                )
            except (TypeError, ValueError, KeyError, RecursionError):
                return RunnerReply(error="codex_output_invalid")


def normalize_events(events: bytes) -> str:
    # Keep vendor diagnostics in this process and return a stable, non-sensitive code.
    diagnostics = events.lower()
    if any(value in diagnostics for value in (b"usage_limit_reached", b"quota", b"429")):
        return "codex_quota_exhausted"
    if any(value in diagnostics for value in (b"unauthorized", b"401", b"login required")):
        return "codex_auth_required"
    return "codex_outcome_unknown"


def completed_tokens(events: BinaryIO) -> int | None:
    events.seek(0)
    for line in events:
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(entry, dict) or entry.get("type") != "turn.completed":
            continue
        usage = entry.get("usage")
        if isinstance(usage, dict):
            input_tokens, output_tokens = usage.get("input_tokens"), usage.get("output_tokens")
            if (
                type(input_tokens) is int
                and type(output_tokens) is int
                and min(input_tokens, output_tokens) >= 0
            ):
                return input_tokens + output_tokens
    return None


class PrivateRunner(socketserver.UnixStreamServer):
    request_queue_size = 4

    def __init__(self, path: str, executable: str, home: str, owner: str, binding: str) -> None:
        self.executable = executable
        self.env = {
            "PATH": "/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "HOME": home,
            "CODEX_HOME": str(Path(home) / ".codex"),
            "HTTPS_PROXY": os.environ.get("ORPHEUS_CODEX_PROXY", ""),
            "HTTP_PROXY": os.environ.get("ORPHEUS_CODEX_PROXY", ""),
        }
        self.owner = owner
        self.binding = binding
        super().__init__(path, RunnerHandler)
        os.chmod(path, 0o660)


class RunnerHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(2)
        server = self.server
        assert isinstance(server, PrivateRunner)
        try:
            data = self.rfile.readline(MAX_MESSAGE + 1)
            if len(data) > MAX_MESSAGE or not data.endswith(b"\n"):
                return
            request = RunnerRequest.model_validate_json(data)
            if request.owner != server.owner or request.binding != server.binding:
                reply = RunnerReply(error="codex_binding_unavailable")
            else:
                reply = execute_cli(server.executable, server.env, request, self.connected)
        except (OSError, ValueError, AiError):
            reply = RunnerReply(error="codex_outcome_unknown")
        try:
            self.wfile.write(reply.model_dump_json().encode() + b"\n")
        except OSError:
            return

    def connected(self) -> bool:
        try:
            # Timeout-mode sockets can wait before recv even with MSG_DONTWAIT.
            readable, _, _ = select([self.request], [], [], 0)
            return not readable or bool(self.request.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT))
        except BlockingIOError:
            return True
        except OSError:
            return False


def main() -> None:
    if os.geteuid() == 0 or not os.environ.get("ORPHEUS_CODEX_PROXY"):
        raise SystemExit("The Codex runner requires an isolated non-root service and egress proxy.")
    if "NoNewPrivs:\t1" not in Path("/proc/self/status").read_text():
        raise SystemExit("Start the runner with the documented sandbox service.")
    path = Path(os.environ["ORPHEUS_CODEX_SOCKET"])
    executable = Path(os.environ["ORPHEUS_CODEX_EXECUTABLE"])
    home = Path(os.environ["ORPHEUS_CODEX_HOME"])
    if not all(item.is_absolute() for item in (path, executable, home)):
        raise SystemExit("Runner paths must be absolute.")
    with PrivateRunner(
        str(path),
        str(executable),
        str(home),
        os.environ["ORPHEUS_PRIVATE_AI_OWNER_ID"],
        os.environ["ORPHEUS_CODEX_BINDING"],
    ) as server:
        server.serve_forever()
