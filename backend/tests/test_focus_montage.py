"""Regression checks for the source-space renderer and its word clock."""

import pytest
from app.application.videos.detail_motion import DetailStyle, Motion
from app.application.videos.reel_media import Word
from app.application.videos.reference_plan import build_plan
from app.application.videos.storyboard import FocusDecisions
from app.infrastructure.video.detail_motion import DetailPicture
from PIL import Image, ImageDraw
from pydantic import TypeAdapter


def test_focus_arrives_on_frame_containing_word_and_requires_hold():
    words = [
        Word(text="Найдите", start_ms=0, end_ms=340),
        Word(text="метку", start_ms=355, end_ms=550),
    ]
    choice = FocusDecisions.model_validate(
        {
            "target_percent": {"presenter": 0, "photo": 100, "chart": 0, "insert": 0},
            "mix_reason": "The original contains the answer",
            "detail_style": {},
            "captions": [{"first": 0, "last": 1}],
            "scenes": [
                {
                    "start_word": 0,
                    "result_word": 1,
                    "visual": {"kind": "photo", "asset": "a", "intent": "highlight"},
                    "source": "Original print",
                    "direction": "Hold the registration mark",
                }
            ],
        }
    )

    def build(samples, style):
        return build_plan(choice, words, samples, 1000, "edit", "ru", {"a"}, style)

    assert build(1000, choice.detail_style).scenes[0].result_frame == 10
    with pytest.raises(ValueError, match="12 frames"):
        build(600, choice.detail_style)
    with pytest.raises(ValueError, match="Focus style"):
        build(1000, None)


def test_registered_cut_and_wipe_hold_the_fixed_mark(tmp_path):
    paths = {}
    for key, offset, color in (("first", 0, "red"), ("second", 10, "blue")):
        image = Image.new("RGB", (100, 100), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((49 + offset, 49, 51 + offset, 51), fill="black")
        draw.rectangle((54 + offset, 54, 58 + offset, 58), fill=color)
        paths[key] = tmp_path / (key + ".png")
        image.save(paths[key])
    box = {"left": 0.25, "top": 0.25, "right": 0.75, "bottom": 0.75}
    for transition in ("cut", "wipe"):
        motion = TypeAdapter(Motion).validate_python(
            {
                "kind": "compare",
                "region": box,
                "crop": box,
                "anchor": (0.5, 0.5),
                "second_anchor": (0.6, 0.5),
                "second_asset": "second",
                "transition": transition,
            }
        )
        view = DetailPicture(paths["first"], motion, paths, DetailStyle(), "en")
        first, last = view.render(0), view.render(1)
        assert first.getpixel((476, 476)) == last.getpixel((476, 476)) == (0, 0, 0, 255)
        assert first.getpixel((590, 590))[0] == 255
        assert last.getpixel((590, 590))[2] == 255
        if transition == "cut":
            assert view.render(0.999).tobytes() == first.tobytes()


def test_parallax_with_opaque_foreground_falls_back_to_original(tmp_path):
    path = tmp_path / "original.png"
    original = Image.new("RGB", (80, 80), "navy")
    ImageDraw.Draw(original).rectangle((8, 8, 72, 72), fill="orange")
    original.save(path)
    motion = TypeAdapter(Motion).validate_python(
        {
            "kind": "parallax",
            "direction": "left",
            "margin": 0.08,
            "foreground": "fg",
            "background": "bg",
        }
    )
    view = DetailPicture(path, motion, {"fg": path, "bg": path}, DetailStyle(), "ru")
    assert view.fallback and view.render(0).tobytes() != view.render(1).tobytes()
