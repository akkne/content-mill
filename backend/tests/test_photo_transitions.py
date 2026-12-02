import pytest
from app.application.videos.reference_plan import Transition
from app.infrastructure.editing.transitions import EFFECTS, compose
from PIL import Image, ImageDraw


@pytest.mark.parametrize("version", [1, 2, 3])
@pytest.mark.parametrize("kind", EFFECTS)
def test_transition_substitutes_real_frames_and_keeps_endpoints(kind, version):
    before = Image.new("RGB", (72, 128), "red")
    after = Image.new("RGB", before.size, "blue")
    ImageDraw.Draw(after).rectangle((10, 20, 40, 50), fill="yellow")
    transition = Transition(kind=kind, frames=9, version=version)
    assert compose(before, after, transition, 0).tobytes() == before.tobytes()
    assert compose(before, after, transition, 8).tobytes() == after.tobytes()
    sequence = [compose(before, after, transition, i) for i in range(1, 8)]
    assert all(image.size == before.size for image in sequence)
    assert any(
        image.tobytes() not in (before.tobytes(), after.tobytes()) for image in sequence
    )
    moving = Image.new("RGB", before.size, "green")
    assert any(
        image.tobytes() != compose(before, moving, transition, i).tobytes()
        for i, image in enumerate(sequence, 1)
    )


def test_whip_cuts_between_shots_at_peak_instead_of_showing_a_split_screen():
    previous = Image.new("RGB", (80, 120), "red")
    current = Image.new("RGB", previous.size, "blue")
    cut = Transition(version=3, kind="swipe", frames=9)
    assert compose(previous, current, cut, 3).getextrema() == previous.getextrema()
    assert compose(previous, current, cut, 4).getextrema() == current.getextrema()


def test_foreground_reveals_behind_the_photographed_object():
    previous = Image.new("RGB", (90, 160), "red")
    current = Image.new("RGB", previous.size, "blue")
    cut = Transition(version=3, kind="wipe", frames=9)
    image = compose(previous, current, cut, 4)
    assert image.getpixel((0, 80)) == (255, 0, 0)
    assert image.getpixel((89, 80)) == (0, 0, 255)
    assert image.getpixel((45, 80)) not in {(255, 0, 0), (0, 0, 255)}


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
    from pathlib import Path

    board = json.loads(
        (
            Path(__file__).resolve().parents[2] / "docs/edit/focus/storyboard.json"
        ).read_bytes()
    )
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
    assert selected == [(3, "wipe"), (8, "swipe"), (11, "dissolve")]
    for scene in board["scenes"]:
        if transition := scene["visual"].get("transition"):
            assert (
                scene["start_frame"] + transition["frames"] - 1 <= scene["result_frame"]
            )
