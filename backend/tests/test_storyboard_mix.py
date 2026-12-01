from types import SimpleNamespace

import pytest
from app.application.videos.reel_media import Word
from app.application.videos.reference_plan import Decision, Scene
from app.application.videos.storyboard import ScreenTime, storyboard


def test_mix_counts_a_masked_photo_once_and_preserves_agent_directions():
    shots = [
        (25, {"kind": "face"}),
        (50, {"kind": "reveal"}),
        (10, {"kind": "share", "percent": 7}),
        (15, {"kind": "calendar", "header": "Июль", "first": 1, "last": 3}),
    ]
    scenes = []
    start = 0
    for length, visual in shots:
        fields = Decision(start_word=0, result_word=0, source="бриф", visual=visual)
        scenes.append(
            Scene(
                **fields.model_dump(),
                start_frame=start,
                result_frame=start,
                end_frame=start + length,
                direction="Показать названный предмет",
                source_word_ids=[0],
            )
        )
        start += length
    plan = SimpleNamespace(
        scenes=scenes,
        frames=start,
        fps=30,
        language="ru",
        width=1080,
        height=1920,
        captions=[],
        numbers=[],
        words=[Word(text="предмет", start_ms=0, end_ms=150)],
    )
    target = ScreenTime(presenter=25, photo=50, chart=10, insert=15)
    choice = SimpleNamespace(target_percent=target, mix_reason="История с предметом")
    board = storyboard(plan, choice)
    assert board["actual_percent"] == target.model_dump()
    task = board["scenes"][1]
    assert task["executor"] == "photo_editor" and task["format"] == "photo"
    assert task["visual"]["kind"] == "reveal" and task["end_frame"] == 75
    assert task["direction"] == "Показать названный предмет"
    choice.target_percent = ScreenTime(presenter=25, photo=70, chart=0, insert=5)
    with pytest.raises(ValueError, match="measured"):
        storyboard(plan, choice)
    with pytest.raises(ValueError, match="total 100"):
        ScreenTime(presenter=25, photo=50, chart=10, insert=10)


def test_thirty_seconds_with_one_long_animation_requires_three_beats():
    from app.application.videos.reference_plan import MotionBrief
    from app.application.videos.storyboard import StoryboardDecisions

    motion = MotionBrief(
        kind="motion_brief",
        category="insert",
        subject="Книга",
        opening="У нижней строки",
        action="Поднимается",
        result="На первой строке",
    )
    plan = SimpleNamespace(
        scenes=[
            SimpleNamespace(
                visual=motion,
                start_frame=0,
                end_frame=225,
                source_word_ids=[0],
                result_word=0,
                model_dump=lambda **kw: {},
            )
        ],
        frames=900,
        fps=30,
        words=[Word(text="возглавила", start_ms=100, end_ms=400)],
    )
    choice = StoryboardDecisions.model_construct(
        target_percent=ScreenTime(presenter=25, photo=50, chart=0, insert=25)
    )
    with pytest.raises(ValueError, match="at least 3"):
        storyboard(plan, choice)
