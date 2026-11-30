from pathlib import Path

import pytest
from app.application.videos.reference_plan import Transition
from app.infrastructure.editing.transitions import EFFECTS, compose
from PIL import Image, ImageDraw


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("kind", EFFECTS)
def test_transition_substitutes_real_frames_and_keeps_endpoints(kind, version):
    before = Image.new("RGB", (72, 128), "red")
    after = Image.new("RGB", before.size, "blue")
    ImageDraw.Draw(after).rectangle((10, 20, 40, 50), fill="yellow")
    transition = Transition(kind=kind, frames=11, version=version)
    assert compose(before, after, transition, 0).tobytes() == before.tobytes()
    assert compose(before, after, transition, 10).tobytes() == after.tobytes()
    middle = compose(before, after, transition, 5)
    assert middle.size == before.size
    assert middle.tobytes() not in (before.tobytes(), after.tobytes())
    next_video_frame = Image.new("RGB", before.size, "green")
    assert (
        middle.tobytes() != compose(before, next_video_frame, transition, 5).tobytes()
    )


def test_swipe_moves_both_images_horizontally():
    previous = Image.new("RGB", (20, 10), "black")
    current = previous.copy()
    ImageDraw.Draw(previous).point((2, 4), fill="red")
    ImageDraw.Draw(current).point((18, 4), fill="blue")
    frame = compose(previous, current, Transition(kind="swipe", frames=3), 1)
    assert frame.getpixel((12, 4)) == (255, 0, 0)
    assert frame.getpixel((8, 4)) == (0, 0, 255)


def test_demo_keeps_michelin_clock_and_pins_transition_before_result():
    import json

    demo = Path(__file__).resolve().parents[2] / "docs/edit/focus/storyboard.json"
    board = json.loads(demo.read_text())
    assert board["format_frames"] == {
        "presenter": 227,
        "photo": 481,
        "chart": 0,
        "insert": 49,
    }
    selected = [
        (shot["scene"], shot["visual"]["transition"]["kind"])
        for shot in board["scenes"]
        if shot["visual"].get("transition")
    ]
    assert selected == [(3, "dissolve"), (8, "swipe")]
    for scene in board["scenes"]:
        if transition := scene["visual"].get("transition"):
            assert (
                scene["start_frame"] + transition["frames"] - 1 <= scene["result_frame"]
            )
