"""Regression checks for the source-space renderer and its word clock."""

from pathlib import Path

import pytest
from app.application.videos.detail_motion import DetailStyle, Motion
from app.application.videos.reel_media import Word
from app.application.videos.reference_plan import ReferencePlan, build_plan
from app.application.videos.storyboard import FocusDecisions
from app.infrastructure.starter_prompts.templates import load_catalog
from app.infrastructure.video.detail_motion import DetailPicture
from PIL import Image, ImageDraw
from pydantic import TypeAdapter


def test_focus_preserves_michelin_catalog_and_shared_instructions(published_release):
    catalog = load_catalog()
    base = catalog.template("michelin")
    focus = catalog.template("focus")
    assert base.documents()[:-1] == focus.documents()[:-1]
    assert base.documents()[-1].content != focus.documents()[-1].content
    assert b"41,67%" in focus.documents()[-1].content
    assert not any(
        p.endswith((".mp4", "storyboard.json", "reels_spec.md"))
        for p in focus.material_paths()
    )
    assert set(base.material_paths()) - set(focus.material_paths()) == {
        "materials/storyboard-decisions.schema.json"
    }
    assert "reference_examples" not in focus.style["planner"]["context"]


def test_focus_arrives_on_frame_containing_word_and_requires_presenter_and_hold():
    times = [0, 1000, 1355, 4000, 4500, 7000, 7500, 9000]
    words = [Word(text="слово", start_ms=t, end_ms=t + 100) for t in times]
    face = {"kind": "face"}
    card = {"kind": "photo", "asset": "a"}
    scenes = [
        {
            "start_word": i,
            "result_word": 2 if i == 1 else i,
            "visual": visual,
            "source": "Снимок",
            "direction": "Удержать метку",
        }
        for i, visual in [
            (0, face),
            (1, {**card, "intent": "highlight"}),
            (3, face),
            (4, card),
            (5, face),
            (6, card),
            (7, face),
        ]
    ]
    params = {
        "target_percent": {
            "presenter": 25,
            "photo": 41.67,
            "chart": 13.33,
            "insert": 20,
        },
        "mix_reason": "Хронометраж Мишлен",
        "detail_style": {},
        "scenes": scenes,
        "captions": [{"first": 0, "last": 3}, {"first": 4, "last": 7}],
    }
    choice = FocusDecisions.model_validate(params)

    def build(style):
        return build_plan(choice, words, 10000, 1000, "edit", "ru", {"a"}, style)

    assert build(choice.detail_style).scenes[1].result_frame == 40
    with pytest.raises(ValueError, match="Focus style"):
        build(None)
    choice.scenes[1].result_word = 3
    words[3].start_ms = 3990
    choice.scenes[2].offset_frames = 3
    with pytest.raises(ValueError, match="12 frames"):
        build(choice.detail_style)
    choice.scenes[1].result_word = 2
    for scene in choice.scenes:
        if scene.visual.kind == "face":
            scene.visual = choice.scenes[3].visual
    with pytest.raises(ValueError, match="four presenter"):
        build(choice.detail_style)
    with pytest.raises(ValueError):
        FocusDecisions.model_validate(
            {
                **params,
                "target_percent": {
                    "presenter": 0,
                    "photo": 100,
                    "chart": 0,
                    "insert": 0,
                },
            }
        )


def test_archived_voiceover_plan_remains_renderable():
    from zipfile import ZipFile

    path = Path(__file__).resolve().parents[2] / "docs/edit/focus/print-register.zip"
    with ZipFile(path) as archive:
        plan = ReferencePlan.model_validate_json(archive.read("edit-plan.json"))
    assert plan.template_version == 2 and all(
        s.visual.kind != "face" for s in plan.scenes
    )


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


def test_explicit_push_has_sharp_endpoints_and_moves_in_the_middle(tmp_path):
    path = tmp_path / "guide.png"
    img = Image.new("RGB", (90, 160), "white")
    ImageDraw.Draw(img).rectangle((31, 55, 60, 110), fill="red")
    img.save(path)
    crop = {"left": 0.25, "top": 0.25, "right": 0.75, "bottom": 0.75}
    for pace in ("fast", "slow"):
        motion = TypeAdapter(Motion).validate_python(
            {"kind": "zoom", "pace": pace, "end_crop": crop, "region": crop}
        )
        shot = DetailPicture(path, motion, {}, DetailStyle(layout="portrait"), "ru")
        first, mid, last = (shot.render(t) for t in (0, 0.5, 1))
        assert first.size == mid.size == last.size == (1080, 1920)
        red_pixels = [
            frame.getchannel("G").histogram()[0] for frame in (first, mid, last)
        ]
        assert red_pixels[0] < red_pixels[1] < red_pixels[2]
        assert shot.render(1).tobytes() == last.tobytes()


def test_michelin_photo_window_preserves_black_margins_and_rounded_corners():
    from app.infrastructure.video.reference_render import place_in_window

    canvas = Image.new("RGB", (1080, 1920), "blue")
    for color in ("red", "white"):
        place_in_window(canvas, Image.new("RGB", (900, 600), color), "detail")
        assert canvas.getpixel((540, 790)) == Image.new("RGB", (1, 1), color).getpixel(
            (0, 0)
        )
        assert canvas.getpixel((65, 790)) == canvas.getpixel((66, 413)) == (7, 8, 8)
        assert canvas.getpixel((540, 1320)) == (7, 8, 8)


def test_custom_cut_uses_generated_mask_and_preserves_endpoints():
    from app.application.videos.reference_plan import Transition
    from app.infrastructure.editing.transitions import compose

    transition = Transition(
        kind="custom",
        frames=5,
        mask={
            "start": [(0, 0), (0, 0), (0, 1), (0, 1)],
            "end": [(0, 0), (1, 0), (1, 1), (0, 1)],
        },
    )
    previous, current = (Image.new("RGB", (20, 20), color) for color in ("red", "blue"))
    intermediate = compose(previous, current, transition, 2)
    assert intermediate.getpixel((4, 10)) == current.getpixel((4, 10))
    assert intermediate.getpixel((16, 10)) == previous.getpixel((16, 10))
    assert compose(previous, current, transition, 0) == previous
    assert compose(previous, current, transition, 4) == current


def test_caption_contrast_uses_pixels_at_selected_position_and_backdrop():
    from app.domain.subtitles import SubtitleStyle
    from app.infrastructure.video.reference_render import white_caption_band

    frame = Image.new("RGB", (120, 200), "white")
    ImageDraw.Draw(frame).rectangle((0, 100, 119, 199), fill="black")
    box = (10, 0, 100, 20)
    assert white_caption_band(frame, box, 20, SubtitleStyle())
    assert not white_caption_band(frame, box, 120, SubtitleStyle())
    assert not white_caption_band(frame, box, 20, SubtitleStyle(background=True))
    assert not white_caption_band(frame, box, 20, SubtitleStyle(color="#EEEE00"))
