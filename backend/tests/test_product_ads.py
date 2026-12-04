import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.application.videos.product_ad import ProductAd, ProductBoard
from app.application.videos.products import pin_products
from app.application.videos.reel_media import Word
from app.domain.video import InvalidVideo


def node(name, parent=None, kind="folder"):
    return SimpleNamespace(id=uuid4(), name=name, parent_id=parent, kind=kind)


def version(item, number, fmt="image/jpeg"):
    return SimpleNamespace(
        node_id=item.id, name=item.name, id=uuid4(), version=number, format=fmt
    )


def test_product_folders_pin_latest_owned_versions_with_direct_cards():
    brand = node("Бренд")
    root = node("Товары", brand.id)
    jar = node("Банка", root.id)
    image = node("Фото", jar.id, "image")
    card = node("Чашка.md", root.id, "document")
    unrelated = node("Другая папка")
    nodes = [brand, root, jar, image, card, unrelated]
    image1, image2, text = (
        version(image, 1),
        version(image, 2),
        version(card, 1, "markdown"),
    )
    library = [image2, image1, text]
    settings = {"product_ids": [card.id, jar.id, jar.id]}
    assert pin_products(settings, nodes, library, [text]) == [text, image2]
    selected = settings["selected_products"]
    assert [p["name"] for p in selected] == [card.name, jar.name]
    assert selected[1]["files"][0]["id"] == str(image2.id)
    with pytest.raises(InvalidVideo):
        pin_products({"product_ids": [unrelated.id]}, nodes, library, [])


@pytest.mark.parametrize("location_source", [None, "brief", "inferred"])
def test_product_ad_routes_two_products_and_syncs_only_visible_speech(location_source):
    photos = [uuid4(), uuid4()]
    products = [
        {"id": str(uuid4()), "files": [{"id": str(photo), "format": "image/jpeg"}]}
        for photo in photos
    ]
    board = ProductBoard.model_validate(
        {
            "scenes": [
                {
                    "start_word": i,
                    "result_word": i,
                    "products": [
                        {"product_id": product["id"], "photo_id": str(photos[i])}
                    ],
                    "visible_speech": i == 0,
                    "opening": "On the counter",
                    "movement": "Open the lid",
                }
                for i, product in enumerate(products)
            ],
            "captions": [{"first": 0, "last": 1}],
        }
    )
    words = [
        Word(text="Кружка", start_ms=0, end_ms=2300),
        Word(text="Банка", start_ms=3000, end_ms=5700),
    ]
    plan = board.timeline(words, 6000, 1000, "ru", products)
    assert [(s.start_frame, s.end_frame) for s in plan.scenes] == [(0, 90), (90, 180)]
    board.scenes[1].products[0].photo_id = photos[0]
    with pytest.raises(ValueError, match="pinned photos"):
        board.timeline(words, 6000, 1000, "ru", products)
    board.scenes[1].products[0].photo_id = photos[1]
    with pytest.raises(ValueError, match="eight seconds"):
        board.timeline(words, 12000, 1000, "ru", products)

    job = Mock()
    state = {"stage": "ugc_frame", "index": 0, "reel_ms": 6000}
    video = SimpleNamespace(
        id=uuid4(),
        project_id=uuid4(),
        settings={
            "production": state,
            "presenter_photo_id": "avatar",
            "sources": [
                {"id": s, "format": "image/jpeg"} for s in ["avatar", *map(str, photos)]
            ],
        },
    )
    assets = {
        "storyboard.json": board.model_dump_json().encode(),
        "edit-plan.json": plan.model_dump_json().encode(),
        "narration.wav": b"master",
    }
    if location_source:
        video.settings["product_video_model"] = "heygen-video-1"
        assets["storyboard.json"] = json.dumps(
            {
                **board.model_dump(mode="json"),
                "location_source": location_source,
                "location": "Florist counter with side light",
            }
        ).encode()
        job.clips.submit.side_effect = ("heygen:first", "heygen:second")
        job.clips.collect.side_effect = (None, b"first video", b"second video")
    job.artifact.side_effect = lambda _, name: assets[name]
    job.read.side_effect = lambda _, key: ("image/jpeg", key.encode())
    job.preview.render.side_effect = lambda data, _: data
    job.frames.submit.return_value = "frame-order"
    job.frames.collect.side_effect = [None, b"first opening", b"second opening"]
    job.product_clips.submit_shot.return_value = "veo-order"
    job.product_clips.collect.side_effect = [b"first video", b"second video"]
    job.precision.submit.return_value = "sync-order"
    job.precision.collect.return_value = b"synchronised"
    job.editor.inspect.return_value = (8000, "")
    job.editor.narration_excerpt.return_value = b"first line"
    edit = ProductAd(job, video)

    def advance(stop):
        for _ in range(20):
            files, _ = edit.step()
            assets.update({name: body for name, _, _, body in files})
            if state["stage"] == stop:
                return
        pytest.fail("Stage never completed")

    advance("reference_draft")
    assert job.frames.submit.call_count == 2
    assert job.frames.submit.call_args_list[1].args[1] == [
        b"avatar",
        b"first opening",
        str(photos[1]).encode(),
    ]
    job.product_clips.submit_shot.assert_not_called()
    state["stage"] = "ugc_video"
    advance("reference_final")
    if location_source:
        assert all(
            json.loads(call.args[0])["filming_location"]
            == "Florist counter with side light"
            for call in job.frames.submit.call_args_list
        )
        assert [c.args[1] for c in job.clips.submit.call_args_list] == [
            b"first opening",
            b"second opening",
        ]
        assert (
            job.clips.submit.call_args_list[0].args[2]
            != job.clips.submit.call_args_list[1].args[2]
        )
        assert job.clips.collect.call_count == 3
        job.product_clips.submit_shot.assert_not_called()
        job.product_clips.collect.assert_not_called()
    else:
        job.clips.submit.assert_not_called()
        assert [c.args[2] for c in job.product_clips.submit_shot.call_args_list] == [
            [str(p).encode()] for p in photos
        ]
    job.precision.submit.assert_called_once()
    job.editor.narration_excerpt.assert_called_once_with(b"master", 0, 3000)
    assert (
        assets["ugc-01-synced.mp4"] == b"synchronised"
        and "ugc-02-synced.mp4" not in assets
    )
    job.lipsync.submit.assert_not_called()
