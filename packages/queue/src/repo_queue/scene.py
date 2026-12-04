from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Template = Literal["kinetic_typography", "fact_cards", "animated_diagrams"]

SceneId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,48}$")]
SceneText = Annotated[str, StringConstraints(min_length=1, max_length=180)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Frame = Annotated[int, Field(ge=0, le=1800)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Animation(StrictModel):
    preset: Literal["fade", "fade_up", "slide", "scale_in", "typewriter"]
    start_frame: Frame
    end_frame: Frame


class Layer(StrictModel):
    id: SceneId
    x: float = Field(ge=0.12, le=0.88)
    y: float = Field(ge=0.12, le=0.82)
    color: Color
    animation: Animation | None = None


class TextLayer(Layer):
    type: Literal["text"]
    text: SceneText
    font_size: int = Field(ge=24, le=92)


class ShapeLayer(Layer):
    type: Literal["shape"]
    shape: Literal["circle", "square"]
    size: float = Field(ge=0.05, le=0.40)


class IconLayer(Layer):
    type: Literal["icon"]
    name: Literal["spark", "check", "arrow"]
    size: float = Field(ge=0.05, le=0.40)


class ChartLayer(Layer):
    type: Literal["chart"]
    values: list[Annotated[int, Field(ge=0, le=100)]] = Field(min_length=1, max_length=8)


class Cut(StrictModel):
    preset: Literal["cut"]
    duration_frames: Literal[0]


class Fade(StrictModel):
    preset: Literal["fade_to_background"]
    duration_frames: int = Field(ge=1, le=30)


class Scene(StrictModel):
    schema_version: Literal[1]
    scene_id: SceneId
    start_frame: Frame
    duration_frames: int = Field(ge=12, le=1800)
    background: Color
    layers: list[
        Annotated[TextLayer | ShapeLayer | IconLayer | ChartLayer, Field(discriminator="type")]
    ] = Field(min_length=1, max_length=12)
    narration_text: SceneText | None = None
    transition_out: Annotated[Cut | Fade, Field(discriminator="preset")]


class Subtitle(StrictModel):
    start_frame: Frame
    end_frame: Frame
    text: SceneText


class SceneManifest(StrictModel):
    schema_version: Literal[1]
    template_version: Literal[1]
    template: Template
    width: Literal[720]
    height: Literal[1280]
    fps: Literal[30]
    duration_frames: Literal[900, 1800]
    codec: Literal["h264"]
    audio: Literal["captions_only", "uploaded"]
    asset_refs: list[str] = Field(max_length=1)
    scenes: list[Scene] = Field(min_length=1, max_length=16)
    subtitle_cues: list[Subtitle] = Field(max_length=64)

    @model_validator(mode="after")
    def validate_timeline(self) -> "SceneManifest":
        if self.audio == "uploaded":
            if len(self.asset_refs) != 1 or str(UUID(self.asset_refs[0])) != self.asset_refs[0]:
                raise ValueError("Invalid narration reference.")
        elif self.asset_refs:
            raise ValueError("Captions-only manifests cannot reference audio.")
        if len({scene.scene_id for scene in self.scenes}) != len(self.scenes):
            raise ValueError("Duplicate scene ID.")
        end = 0
        for scene in self.scenes:
            if (
                scene.start_frame != end
                or scene.transition_out.duration_frames > scene.duration_frames
            ):
                raise ValueError("Invalid scene timeline or transition.")
            end += scene.duration_frames
            if len({layer.id for layer in scene.layers}) != len(scene.layers):
                raise ValueError("Duplicate layer ID.")
            for layer in scene.layers:
                animation = layer.animation
                if animation and not (
                    animation.start_frame < animation.end_frame <= scene.duration_frames
                ):
                    raise ValueError("Animation is outside the scene timeline.")
        if end != self.duration_frames:
            raise ValueError("Scene duration does not match the manifest.")
        caption_end = 0
        for cue in self.subtitle_cues:
            if not (caption_end <= cue.start_frame < cue.end_frame <= end):
                raise ValueError("Subtitle cues must be in order and within the video timeline.")
            caption_end = cue.end_frame
        return self
