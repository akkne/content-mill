"""Contract checks for the exact standalone source and timing delivered by the gallery."""

import math
from io import BytesIO

import av
import pytest
from app.infrastructure.animations.presets import preset_source
from app.infrastructure.starter_prompts.templates import load_catalog
from app.infrastructure.video.reference_graphics import font
from PIL import Image, ImageChops, ImageDraw


@pytest.mark.parametrize(
    "slug",
    [
        "calendar",
        "money",
        "age",
        "statement",
        "share",
        "paths",
        "bars",
        "grid",
        "ring",
        "dial",
        "milestones",
        "rate",
        "chapter-shutter",
        "evidence-file",
        "circle-of-players",
        "decision-fork",
    ],
)
def test_editable_preset_moves_and_holds_its_result(slug, published_release):
    source = preset_source(slug)
    config = source.config
    env = {"Image": Image, "ImageDraw": ImageDraw, "math": math, "font": font}
    exec(source.code, env)  # noqa: S102 - explicit release verification.

    def frame(index, result):
        layer = Image.new("RGBA", (1080, 1920))
        env["draw_frame"](layer, index, config.frames, result, config.params)
        box = layer.getbbox()
        assert box and 60 <= box[0] < box[2] <= 1020 and 220 <= box[1] < box[3] <= 1350
        return layer

    result = frame(config.result_frame, config.result_frame)
    assert frame(0, 0).tobytes() == result.tobytes()
    assert frame(config.frames - 1, config.result_frame).tobytes() == result.tobytes()
    middle = frame(config.result_frame // 2, config.result_frame)
    assert ImageChops.difference(middle, result).getbbox(alpha_only=False)

    preview = load_catalog().preview("animation", slug)
    with av.open(BytesIO(preview)) as clip:
        stream = clip.streams.video[0]
        assert not clip.streams.audio and stream.average_rate == 30
        assert (stream.width, stream.height, stream.frames) == (360, 640, config.frames)
