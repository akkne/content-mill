import base64
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.application.videos.reference_plan import Scene
from app.application.videos.scene_animation import produce_animation, style_previews
from app.domain.knowledge import InvalidNodeOperation


@pytest.mark.parametrize("match", ["shelf", None])
def test_scene_adapts_only_matched_source_and_repairs_rejected_render(match):
    scene = Scene(
        start_word=0,
        result_word=0,
        start_frame=100,
        result_frame=123,
        end_frame=172,
        source_word_ids=[0],
        source="Бриф",
        visual={
            "kind": "motion_brief",
            "category": "insert",
            "subject": "Книга",
            "opening": "На полке",
            "action": "Поднимается",
            "result": "На вершине",
        },
    )
    plan = SimpleNamespace(
        words=[SimpleNamespace(text="возглавила")], language="ru", accent="#ffffff"
    )
    job = Mock()
    template = {
        "name": "Book shelf",
        "code": "pinned source",
        "document_version": "shelf-json",
        "config": {"description": "rise"},
    }
    edit = SimpleNamespace(
        job=job,
        asset=lambda version: version.encode(),
        settings={
            "animation_catalog": {
                "shelf": template,
                "dial": {**template, "document_version": "dial-json"},
            },
            "editing_catalog": {
                "files": {
                    "My animation shelf/shelf.json": {"version": "shelf-json"},
                    "My animation shelf/shelf.mp4": {
                        "version": "clip-1",
                        "format": "video/mp4",
                    },
                    "My animation shelf/dial.json": {"version": "dial-json"},
                    "My animation shelf/dial.mp4": {
                        "version": "clip-2",
                        "format": "video/mp4",
                    },
                    "Transitions/shelf.mp4": {
                        "version": "wrong",
                        "format": "video/mp4",
                    },
                }
            },
        },
        video=SimpleNamespace(title="Гиннесс"),
    )
    design = {
        "name": "Книжная полка",
        "english": "Book shelf",
        "code": "new source",
        "config": {"description": "rise", "params": {}},
    }
    job.model.generate.return_value = json.dumps(
        {"template_id": match, "example_ids": ["shelf", "dial"], "reason": "mechanism"}
    )
    job.model.generate_edit.side_effect = [
        json.dumps(msg)
        for msg in (
            design,
            {
                "approved": True,
                "matches_style": False,
                "observation": "Use the reference palette",
            },
            design,
            {
                "approved": True,
                "matches_style": True,
                "observation": "The book rises to first place",
            },
        )
    ]
    job.preview.motion_strip.side_effect = lambda clip: ([0, 40, 100, 160], clip)
    job.preview.render.side_effect = lambda *a, at_ms: str(at_ms).encode()
    files = [("preview.mp4", "video", "video/mp4", b"clip")]
    job.reference_renderer.animation_files.return_value = files
    assert produce_animation(edit, plan, scene) == files
    selection = json.loads(job.model.generate.call_args.args[1])
    calls = job.model.generate_edit.call_args_list
    args = [json.loads(c.args[1]) for c in calls]
    assert "code" not in selection["templates"]["shelf"]
    assert args[0]["style_reference"] == (template if match else None)
    assert args[2]["correction"] == "Use the reference palette"
    assert args[-1]["sample_frames"] == [0, 11, 23, 71]
    visual = job.reference_renderer.animation_files.call_args.args[0].visual
    assert visual.generated.code == "new source"
    assert visual.template_id == (match or "custom")
    assert scene.visual.kind == "motion_brief"
    references = [base64.b64encode(clip).decode() for clip in (b"clip-1", b"clip-2")]
    assert calls[0].args[2] == calls[2].args[2] == references
    assert calls[1].args[2][:2] == calls[3].args[2][:2] == references
    assert len(calls[3].args[2]) == 6
    assert (
        args[1]["style_examples"]
        == job.reference_renderer.animation_files.call_args.kwargs["style_examples"]
    )
    edit.settings["editing_catalog"]["files"].clear()
    with pytest.raises(InvalidNodeOperation, match="MP4"):
        produce_animation(edit, plan, scene)
    assert job.model.generate.call_count == 1
    assert job.model.generate_edit.call_count == 4
    for call in calls:
        assert call.args[4] == [
            (item, "video/mp4", item.encode()) for item in ("clip-1", "clip-2")
        ]


def test_style_examples_require_a_movie_next_to_the_pinned_document():
    settings = {
        "animation_catalog": {"bars": {"document_version": "pinned"}},
        "editing_catalog": {
            "files": {
                "Анимации/bars.json": {"version": "pinned"},
                "Другие/bars.json": {"version": "different"},
                "Другие/bars.mp4": {"version": "v", "format": "video/mp4"},
            }
        },
    }
    assert style_previews(settings) == {}
