from types import SimpleNamespace

import pytest
from app.application.videos.reel_media import Word
from app.application.videos.reference_plan import CaptionPhrase, DisplayNumber
from app.infrastructure.video import reference_graphics as graphics
from app.infrastructure.video.reference_render import caption_image
from PIL import Image, ImageDraw


@pytest.mark.parametrize(("percent", "color"), [(0, "#2D2E31"), (100, "#E5FF51")])
def test_percent_endpoints(percent, color):
    frame = Image.new("RGB", (1080, 1920))
    graphics.share(
        frame, ImageDraw.Draw(frame), 1, {"accent": "#E5FF51", "percent": percent}
    )
    assert frame.getpixel((540, 695)) == tuple(bytes.fromhex(color[1:]))


def test_counters_hold_exact_final_values(monkeypatch):
    labels = []
    monkeypatch.setattr(
        graphics,
        "label",
        lambda draw, xy, value, *args, **kwargs: labels.append(str(value)),
    )
    frame = Image.new("RGB", (1080, 1920))
    draw = ImageDraw.Draw(frame)
    for value, word in [(1, "ГОД"), (2, "ГОДА"), (11, "ЛЕТ"), (21, "ГОД")]:
        graphics.age(
            frame, draw, 1, {"first": 0, "last": value, "units": ["год", "года", "лет"]}
        )
        assert labels[-2:] == [str(value), word]
    graphics.money(
        frame,
        draw,
        1,
        {"prefix": "$", "first": 800, "last": 30000001, "accent": "yellow"},
    )
    assert labels[-1] == "$30 000 001"
    graphics.rate(
        draw,
        1,
        {"phase": "day", "samples": 5, "minutes": 10, "hours": 10, "accent": "yellow"},
        "ru",
    )
    assert labels[-3:] == ["30 × 10", "300", "ЗА ДЕНЬ"]
    assert graphics.points_at([0, 0.75, 0.1], 1)[-1] == (1008, 983)


def test_cyrillic_caption_wraps_within_safe_area():
    tokens = ["Четырёхсотмиллионная", "инвестиция", "миллиона", "евро"]
    plan = SimpleNamespace(
        profile="numbers",
        accent="#E5FF51",
        words=[
            Word(text=text, start_ms=i * 500, end_ms=i * 500 + 300)
            for i, text in enumerate(tokens)
        ],
        numbers=[DisplayNumber(first=2, last=3, text="€1 000 000")],
    )
    group = CaptionPhrase(first=0, last=3, accent_word=0)
    initial = caption_image(plan, group, 0, True, False)
    complete = caption_image(plan, group, 3, True, False)
    left, _, right, bottom = complete.getbbox()
    assert 45 < left < right < 1035
    assert bottom < complete.height
    assert initial.tobytes() != complete.tobytes()
