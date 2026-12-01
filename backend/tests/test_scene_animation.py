import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.application.videos.reference_plan import Scene
from app.application.videos.scene_animation import produce_animation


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
        "config": {"description": "rise"},
    }
    edit = SimpleNamespace(
        job=job,
        settings={"animation_catalog": {"shelf": template}},
        video=SimpleNamespace(title="Гиннесс"),
    )
    design = {
        "name": "Книжная полка",
        "english": "Book shelf",
        "code": "new source",
        "config": {"description": "rise", "params": {}},
    }
    job.model.generate.side_effect = [
        json.dumps(msg)
        for msg in (
            {"template_id": match, "reason": "mechanism"},
            design,
            {"approved": False, "observation": "Only text moved"},
            design,
            {"approved": True, "observation": "The book rises to first place"},
        )
    ]
    job.preview.render.side_effect = lambda *a, at_ms: str(at_ms).encode()
    files = [("preview.mp4", "video", "video/mp4", b"clip")]
    job.reference_renderer.animation_files.return_value = files
    assert produce_animation(edit, plan, scene) == files
    args = [json.loads(c.args[1]) for c in job.model.generate.call_args_list]
    assert "code" not in args[0]["templates"]["shelf"]
    assert args[1]["style_reference"] == (template if match else None)
    assert args[3]["correction"] == "Only text moved"
    assert args[-1]["sample_frames"] == [0, 11, 23, 71]
    visual = job.reference_renderer.animation_files.call_args.args[0].visual
    assert visual.generated.code == "new source"
    assert visual.template_id == (match or "custom")
    assert scene.visual.kind == "motion_brief"
