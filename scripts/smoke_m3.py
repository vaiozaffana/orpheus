"""Render one narrated fixture or one explicitly authorized private Codex production."""

import io
import os
import wave
from argparse import ArgumentParser
from array import array
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from math import pi, sin
from pathlib import Path
from time import monotonic, sleep
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from httpx import Client, Response, TransportError
from smoke_m2 import account

TEXT = "One shape moves across the screen. One title fades in."


@contextmanager
def authorized_operator(base: str) -> Iterator[Client]:
    with Client(base_url=base, timeout=20, trust_env=False) as client:
        response = client.post(
            "/api/auth/sign-in/email",
            json={
                "email": os.environ["ORPHEUS_SMOKE_EMAIL"],
                "password": os.environ["ORPHEUS_SMOKE_PASSWORD"],
            },
        )
        assert response.status_code == 200, "Operator session is unavailable."
        yield client


def check(response: Response, status: int) -> Any:
    assert response.status_code == status, f"Expected HTTP {status}, got {response.status_code}."
    return response.json()


def wav_fixture() -> bytes:
    buffer = io.BytesIO()
    voice = array("h", (int(1100 * sin(2 * pi * 220 * t / 8000)) for t in range(30 * 8000)))
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        output.writeframes(voice.tobytes())
    return buffer.getvalue()


def smoke(owner: Client, outsider: Client, output: Path, live: bool) -> None:
    preflight: dict[str, object] = {}
    if live:
        planner, harness = (
            os.environ["ORPHEUS_SMOKE_PLANNER_ID"],
            os.environ["ORPHEUS_SMOKE_CODEX_ID"],
        )
        rows = {row["id"]: row for row in check(owner.get("/connections"), 200)}
        assert rows[planner]["provider"] == "openai_compatible"
        assert rows[harness]["provider"] == "codex"
        probe = check(owner.post(f"/connections/{harness}/probe"), 200)
        assert probe["status"] == "ready" and probe["version"] == "0.173.0", probe["status"]
        preflight = {
            "planningConnectionId": planner,
            "executionConnectionId": harness,
            "acknowledgeProviderUsage": True,
            "maxHarnessCalls": 1,
            "maxHarnessSeconds": 120,
            "maxPlanningTokens": 8192,
        }

    project = check(owner.post("/projects", json={"title": "M3 acceptance smoke"}), 201)
    path = f"/projects/{project['id']}"
    check(owner.patch(path, json={"language": "en"}), 200)
    script = check(owner.post(f"{path}/scripts", json={"content": TEXT}), 201)
    preflight["scriptRevisionId"] = script["id"]

    if not live:
        upload = check(
            owner.post(
                f"{path}/narration?language=en",
                headers={"Content-Type": "audio/wav"},
                content=wav_fixture(),
            ),
            201,
        )
        assert upload["durationFrames"] == 900
        preflight["narrationAssetId"] = upload["id"]

    plan = check(owner.post(f"{path}/preflight", json=preflight), 201)
    expected = "byok_and_codex_subscription" if live else "demo"
    assert plan["paymentSource"] == expected
    assert plan["narration"] == ("captions_only" if live else "uploaded")
    run = check(
        owner.post(
            f"{path}/runs",
            json={"planId": plan["planId"], "confirmed": True},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        202,
    )
    run_url = f"/runs/{run['runId']}"
    print(f"Accepted {expected} run {run['runId']}", flush=True)
    end = monotonic() + 600
    while monotonic() < end:
        try:
            response = owner.get(run_url)
        except TransportError:
            sleep(2)
            continue
        if response.status_code == 503:
            sleep(2)
            continue
        state = check(response, 200)
        if state["status"] == "succeeded":
            break
        if state["status"] in ("needs_action", "failed", "cancelled"):
            raise RuntimeError(f"Run stopped with {state['status']}: {state['errorCode']}")
        sleep(2)
    else:
        raise RuntimeError(
            "Run timed out while polling. Inspect the same run before any new smoke."
        )
    if live:
        planner_view = check(
            owner.get(f"/connections/{preflight['planningConnectionId']}/capabilities"), 200
        )
        assert planner_view["status"] == "generation_verified"

    url = f"/assets/{state['assetId']}/download"
    expected_denial = 401 if live else 404
    assert outsider.get(run_url).status_code == expected_denial
    assert outsider.get(url).status_code == expected_denial
    video = owner.get(url)
    assert video.status_code == 200 and video.headers["content-type"] == "video/mp4"
    assert b"ftyp" in video.content[:16]
    with output.open("xb") as file:
        file.write(video.content)
    print(f"Owner-only MP4 {output.name}, SHA256 {sha256(video.content).hexdigest()}")


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    internal = os.environ.get("ORPHEUS_INTERNAL_URL", "")
    base = os.environ.get("ORPHEUS_SMOKE_API_URL", internal) if args.live else internal
    address = urlsplit(base)
    loopback = address.scheme == "http" and address.hostname in ("127.0.0.1", "localhost", "::1")
    if (
        address.username
        or address.password
        or not (loopback or args.live and address.scheme == "https")
    ):
        parser.error("Use the configured loopback API or the authorized private HTTPS endpoint.")
    if not args.output.parent.is_dir() or args.output.exists():
        parser.error("An existing evidence directory and a new output file are required.")
    owner_context = authorized_operator(base) if args.live else account(base, "m3-narrator")
    outsider_context = (
        Client(base_url=base, timeout=20, trust_env=False)
        if args.live
        else account(base, "m3-outsider")
    )
    with owner_context as owner, outsider_context as outsider:
        smoke(owner, outsider, args.output, args.live)


if __name__ == "__main__":
    main()
