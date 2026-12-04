import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from api.modules.projects.scene import SceneManifest

FIXTURE = Path(__file__).resolve().parents[3] / "packages/contracts/fixtures/scene-v1.json"


def test_shared_scene_fixture() -> None:
    manifest = SceneManifest.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    assert manifest.duration_frames == 900


@pytest.mark.parametrize(
    "override",
    [
        {"src": "https://example.com/video.mp4"},
        {"type": "script", "code": "console.log('fixture')"},
        {"color": "url(https://example.com/pixel)"},
        {"animation": {"preset": "fade", "start_frame": 90, "end_frame": 10}},
    ],
)
def test_rejects_untrusted_layer_fields(override: dict[str, object]) -> None:
    manifest = json.loads(FIXTURE.read_text(encoding="utf-8"))
    manifest["scenes"][0]["layers"][0].update(override)
    with pytest.raises(ValidationError):
        SceneManifest.model_validate(manifest)
