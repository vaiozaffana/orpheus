import io
import os
import wave
from asyncio import timeout
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, Request
from repo_db.models import NarrationAsset
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.modules.projects.schemas import Language
from api.schemas import ApiModel

MAX_BYTES = 12 * 1024 * 1024


class NarrationResponse(ApiModel):
    id: UUID
    language: Language
    duration_frames: int


def inspect_wav(raw: bytes) -> tuple[wave._wave_params, bytes]:
    try:
        with wave.open(io.BytesIO(raw), "rb") as source:
            params = source.getparams()
            if (
                params.sampwidth != 2
                or params.nchannels not in (1, 2)
                or not 8000 <= params.framerate <= 48000
                or not params.framerate <= params.nframes <= 61 * params.framerate
            ):
                raise ValueError("Unsupported WAV parameters.")
            pcm = source.readframes(params.nframes)
            if len(pcm) != params.nframes * params.nchannels * params.sampwidth:
                raise ValueError("Incomplete narration audio.")
            return params, pcm
    except (wave.Error, ValueError, EOFError, OSError) as error:
        raise ValueError("Invalid WAV narration.") from error


def persist_narration(directory: str, raw: bytes, asset_id: UUID) -> tuple[int, str]:
    params, pcm = inspect_wav(raw)
    canonical = io.BytesIO()
    with wave.open(canonical, "wb") as target:
        target.setparams(params)
        target.writeframes(pcm)
    content = canonical.getbuffer()
    path = Path(directory) / f"narration-{asset_id}"
    with path.open("xb") as file:
        try:
            os.fchmod(file.fileno(), 0o600)
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        except OSError:
            path.unlink(missing_ok=True)
            raise
    checksum = sha256(content).hexdigest()
    return round(params.nframes * 30 / params.framerate), checksum


async def upload_narration(
    request: Request,
    database: Session,
    project_id: UUID,
    language: Language,
    directory: str,
) -> NarrationResponse:
    media_type = request.headers.get("content-type", "").partition(";")[0]
    if media_type not in ("audio/wav", "audio/wave", "audio/x-wav"):
        raise HTTPException(415, detail="narration_wav_required")
    data = bytearray()
    try:
        async with timeout(30):
            async for chunk in request.stream():
                if len(data) + len(chunk) > MAX_BYTES:
                    raise HTTPException(413, detail="narration_too_large")
                data.extend(chunk)
    except TimeoutError:
        raise HTTPException(408, detail="narration_upload_timeout") from None
    asset_id = uuid4()
    try:
        frames, checksum = await run_in_threadpool(
            persist_narration, directory, bytes(data), asset_id
        )
    except ValueError:
        raise HTTPException(422, detail="narration_wav_invalid") from None
    database.add(
        NarrationAsset(
            id=asset_id,
            project_id=project_id,
            language=language,
            duration_frames=frames,
            checksum=checksum,
        )
    )
    # A lost commit response may leave a referenced file. Reconcile orphans after the grace period.
    database.commit()
    return NarrationResponse(id=asset_id, language=language, duration_frames=frames)
