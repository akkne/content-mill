"""Each finish must remain visible against the dark preview at phone size."""

from itertools import combinations

from app.domain.subtitles import SubtitleStyle
from app.infrastructure.video.subtitle_layer import styled_layer
from PIL import Image, ImageChops


def test_caption_finishes_are_distinct_at_phone_size():
    words = [("БЕЛЫЙ", False, True), ("АКЦЕНТ", True, True)]
    frames = []
    for finish in ("outline", "shadow", "depth"):
        layer = styled_layer(words, SubtitleStyle(finish=finish))
        frame = Image.new("RGB", layer.size, "#101012")
        frame.paste(layer, mask=layer)
        frames.append(frame.resize((360, layer.height // 3), Image.Resampling.LANCZOS))
    for first, second in combinations(frames, 2):
        difference = ImageChops.difference(first, second).convert("L")
        assert sum(difference.histogram()[16:]) > 120


def test_type_and_effect_geometry_and_ink_are_independent():
    from app.infrastructure.video.subtitle_layer import subtitle_masks

    words = [("Тихий", False, True), ("свет", True, True)]
    style = SubtitleStyle(
        preset="inter",
        finish="depth",
        shadow="on",
        letter_case="original",
        font_size=84,
        weight=450,
        italic=True,
        underline=True,
        tracking=4,
        alignment="left",
        stroke_width=8,
        stroke_position="inner",
        shadow_angle=-90,
        shadow_distance=30,
        shadow_spread=5,
        background=True,
    )
    masks = subtitle_masks(words, style)
    assert all(m.getbbox() for m in masks)
    hidden = subtitle_masks([words[0], ("свет", True, False)], style)
    assert hidden[0].tobytes() == masks[0].tobytes()
    assert hidden[8].getbbox() is None
    assert masks[1].getbbox()[1] < masks[7].getbbox()[1]
    recolored = style.model_copy(
        update={"color": "#000055", "shadow_opacity": 25, "stroke_color": "#FF8800"}
    )
    assert all(
        a.tobytes() == b.tobytes()
        for a, b in zip(masks, subtitle_masks(words, recolored), strict=True)
    )
    assert (
        styled_layer(words, style).tobytes() != styled_layer(words, recolored).tobytes()
    )
    cases = ("original", "upper", "lower")
    assert (
        len(
            {
                subtitle_masks(words, style.model_copy(update={"letter_case": case}))[
                    7
                ].tobytes()
                for case in cases
            }
        )
        == 3
    )
    for align in ("center", "right"):
        moved = subtitle_masks(words, style.model_copy(update={"alignment": align}))
        assert moved[7].getbbox()[0] > masks[7].getbbox()[0]
    for mask in masks:
        x, y, r, b = mask.getbbox()
        assert 0 < x < r < mask.width and 0 < y < b < mask.height


def test_stroke_placement_and_legacy_settings():
    from app.infrastructure.video.subtitle_layer import caption_y, subtitle_masks

    words = [("Glyph", False, True)]
    style = SubtitleStyle.model_validate(
        {
            "preset": "michelin",
            "finish": "shadow",
            "color": "#FFFFFF",
            "accent": "#E5FF51",
        }
    )
    assert style.has_shadow and style.stroke == 1
    assert caption_y(style, 120, 1320) == 1320
    assert (
        caption_y(style.model_copy(update={"placement": "bottom"}), 120, 1320) == 1704
    )
    rings = [
        subtitle_masks(
            words,
            style.model_copy(update={"stroke_width": 8, "stroke_position": position}),
        )[5]
        for position in ("inner", "center", "outer")
    ]
    assert rings[0].getbbox()[0] > rings[1].getbbox()[0] > rings[2].getbbox()[0]
