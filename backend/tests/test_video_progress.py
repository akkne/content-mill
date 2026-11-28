from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.domain.video import Video


@pytest.mark.parametrize("overlays", [False, True])
def test_progress_tracks_saved_preparation_and_first_scene(overlays):
    state = {"stage": "reference_analysis", "files": {}}
    settings = {
        "production": state,
        "duration": 20,
        "short_shots": True,
        "generated_overlays": overlays,
        "sources": [
            {"id": "a", "format": "image/png"},
            {"id": "b", "format": "video/mp4"},
            {"id": "c", "format": "audio/wav"},
        ],
    }
    video = Video(
        uuid4(), uuid4(), "Test", "generating", settings, "", "", [], datetime.now(UTC)
    )
    checkpoints = [video.progress()]
    state["files"]["reference-a.json"] = {}
    checkpoints.append(video.progress())
    for stage in ("storyboard", "frame", "collect_frame", "submit", "collect"):
        state["stage"] = stage
        checkpoints.append(video.progress())
        assert video.progress() == checkpoints[-1]
    state.update(stage="frame", index=1)
    checkpoints.append(video.progress())
    assert checkpoints == sorted(set(checkpoints))
    video.status = "failed"
    assert video.progress() == checkpoints[-1]
    state["stage"] = "render"
    assert checkpoints[-1] < video.progress() < 100
    video.status = "ready"
    assert video.progress() == 100
