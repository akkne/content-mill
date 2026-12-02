import json
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.application.agents.ports import AgentScope
from app.application.videos.narration import prepare_narration
from app.application.videos.text import VideoTextGenerator
from app.domain.project import ProjectContext
from app.domain.video import Video


@pytest.mark.parametrize(
    ("narrator", "target"),
    [({"speed": 0.7}, 62), ({"speed": 1.05}, 92), ({"speed": 1.2}, 106), ({}, 97)],
)
def test_writer_uses_selected_narrator_speed(narrator, target):
    model = Mock()
    model.generate.return_value = json.dumps({"script": "Example", "caption": "Post"})
    scope = AgentScope(uuid4(), uuid4())
    settings = {
        "duration": 40,
        "language": "English",
        "narration_first": True,
        "narrator": narrator,
        "platform": "Reels",
        "method": "Story",
        "brief": "Test",
    }
    writer = VideoTextGenerator(model, Mock())
    context = ProjectContext(scope.project_id, 1, "", [], [], [], "", [], [])
    writer.prepare(scope, "Test", settings, context, [])
    payload = json.loads(model.generate.call_args.args[1])
    assert payload["target_words"] == target
    assert payload["speech_speed"] == narrator.get("speed", 1.1)

    settings["narration_revision"] = {
        "previous_script": "Example",
        "recorded_ms": 33672,
        "target_words": 93,
    }
    writer.prepare(scope, "Test", settings, context, [])
    payload = json.loads(model.generate.call_args.args[1])
    assert payload["target_words"] == 93
    assert payload["narration_revision"] == settings["narration_revision"]


@pytest.mark.parametrize("measured", [33672, 35999, 36000, 44000, 44001])
def test_recording_is_measured_before_timing_or_render(measured):
    state = {
        "stage": "collect_narration",
        "operation": "first",
        "narration_request": str(uuid4()),
        "allow_narration_revision": True,
    }
    video = Video(
        uuid4(),
        uuid4(),
        "Test",
        "generating",
        {"production": state, "duration": 40},
        " ".join(["word"] * 78),
        "",
        [],
        datetime.now(UTC),
    )
    worker = Mock()
    worker.editor.narration_track.return_value = (b"audio", measured)
    files, _ = prepare_narration(worker, video)
    if 36000 <= measured <= 44000:
        assert state["reel_ms"] == measured and state["stage"] == "narration_timing"
        assert files == [("narration.wav", "audio", "audio/wav", b"audio")]
    else:
        assert not files and state["stage"] == "script"
        assert "narration_request" not in state and "operation" not in state
        assert state["narration_measurement"]["target_words"] == round(
            78 * 40000 / measured
        )
        state.update(stage="collect_narration", operation="second")
        assert prepare_narration(worker, video) == ([], 0)
        assert video.status == "draft" and state["stage"] == "narration"
        assert "reel_ms" not in state
