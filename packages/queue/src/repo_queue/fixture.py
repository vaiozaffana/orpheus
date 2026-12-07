from textwrap import wrap
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def integer_from_json(value: object) -> object:
    # Protobuf Value carries JSON numbers as doubles even when the value is an integer.
    return int(value) if isinstance(value, float) and value.is_integer() else value


JsonInteger = Annotated[int, BeforeValidator(integer_from_json)]


class SceneIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ordinal: JsonInteger = Field(ge=0, lt=16)
    start_frame: JsonInteger = Field(ge=0, lt=1800)
    duration_frames: JsonInteger = Field(ge=12, le=1800)
    text: str = Field(min_length=1, max_length=90)
    visual_direction: str | None = Field(default=None, min_length=1, max_length=180)


def plan_scenes(content: str, total_frames: int) -> list[SceneIntent]:
    captions = wrap(content, width=90)
    if not 1 <= len(captions) <= 16:
        raise ValueError("Local renders support up to 16 short scenes. Shorten the saved script.")
    count = len(captions)
    return [
        SceneIntent(
            ordinal=index,
            start_frame=index * total_frames // count,
            duration_frames=(index + 1) * total_frames // count - index * total_frames // count,
            text=text,
        )
        for index, text in enumerate(captions)
    ]


def render_scene(intent: SceneIntent) -> dict[str, object]:
    return {
        "schema_version": 1,
        "scene_id": f"scene-{intent.ordinal + 1}",
        "start_frame": intent.start_frame,
        "duration_frames": intent.duration_frames,
        "background": ["#101b2d", "#162a22", "#241d3c"][intent.ordinal % 3],
        "layers": [
            {
                "id": "script",
                "type": "text",
                "text": intent.text,
                "x": 0.5,
                "y": 0.43,
                "color": "#f8fafc",
                "font_size": 52,
                "animation": {"preset": "fade_up", "start_frame": 0, "end_frame": 35},
            },
            {
                "id": "marker",
                "type": "icon",
                "name": "spark",
                "x": 0.5,
                "y": 0.73,
                "color": "#7dd3fc",
                "size": 0.09,
                "animation": {"preset": "scale_in", "start_frame": 9, "end_frame": 30},
            },
        ],
        "transition_out": {"preset": "cut", "duration_frames": 0},
    }


def subtitle_cue(intent: SceneIntent) -> dict[str, object]:
    return {
        "start_frame": intent.start_frame,
        "end_frame": intent.start_frame + intent.duration_frames,
        "text": intent.text,
    }


def build_manifest(
    template: object,
    duration_seconds: int,
    intents: list[SceneIntent],
    scenes: list[dict[str, object]],
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "template_version": 1,
        "template": template,
        "width": 720,
        "height": 1280,
        "fps": 30,
        "duration_frames": duration_seconds * 30,
        "codec": "h264",
        "audio": "captions_only",
        "asset_refs": [],
        "scenes": scenes,
        "subtitle_cues": [subtitle_cue(intent) for intent in intents],
    }
