import hashlib
import json
from contextlib import nullcontext
from threading import Barrier
from types import SimpleNamespace as Obj

import pytest
from app.application.videos.photo_selection import (
    Candidate,
    collection,
    pick_photo,
    replacement,
)
from app.application.videos.reference_plan import Card, PhotoBrief, PhotoSource


def setup_edit():
    brief = PhotoBrief(
        subject="Киоск",
        cue="у киоска",
        duration_seconds=1,
        query="kiosk",
        image_type="documentary",
        era="1960",
        place="Riga",
    )
    source = PhotoSource(
        title="Kiosk",
        page="https://example.org/kiosk",
        author="Photo Archive",
        terms="CC0",
        credit="Photo Archive · CC0",
        evidence="A kiosk in Riga, 1960.",
    )
    candidate = Candidate(source, "external", "catalogue page")
    calls = []

    def candidates(origin):
        calls.append(origin)
        return [candidate]

    def generate(_, payload, images):
        if not images:
            return json.dumps(
                {
                    "queries": ["Riga kiosk", "newsstand"],
                    "subject": "Киоск",
                    "illustrative": False,
                }
            )
        assert len(set(images)) == 3
        return json.dumps(
            {
                "subject_matches": True,
                "composition_works": True,
                "documented": True,
                "framing": "detail",
                "evidence_quote": "kiosk",
                "era_quote": "1960",
                "place_quote": "Riga",
                "reason": "The subject and caption fit.",
            }
        )

    kb = Obj(videos=Obj(sources=lambda p: []), knowledge=Obj(list=lambda p: []))
    state = {}
    edit = Obj(
        state=state,
        settings={},
        video=Obj(project_id=1, status="generating"),
        job=Obj(
            work=lambda: nullcontext(kb),
            reference_renderer=Obj(
                photo_trial=lambda *args: (
                    "image/jpeg",
                    b"original",
                    {"whole": b"whole", "detail": b"detail"},
                )
            ),
            model=Obj(generate=generate),
            photo_catalog=Obj(
                search=lambda q: candidates("catalog"),
                browse=lambda q: candidates("chromium"),
                fetch=lambda c: b"image",
            ),
        ),
    )
    scene = Obj(
        visual=Card(kind="photo", brief=brief),
        direction="Show the kiosk",
        start_frame=30,
        end_frame=60,
    )
    plan = Obj(scenes=[scene], fps=30, language="ru", model_dump=dict)
    return edit, plan, calls, candidate, kb


def test_photo_pin_and_offline_credits():
    edit, plan, calls, _, _ = setup_edit()
    files, _ = pick_photo(edit, plan)
    receipt = json.loads(files[-1][-1])
    assert calls == ["catalog"]
    assert files[0][-1] == b"image" and files[1][-1] == b"detail"
    assert receipt["page_snapshot"] == "catalogue page"
    files, _ = pick_photo(edit, plan)
    assert calls == ["catalog"] and edit.state["stage"] == "reference_draft"
    assert plan.scenes[0].visual.sha256 == hashlib.sha256(b"image").hexdigest()
    assert plan.scenes[0].visual.framing == "detail"
    assert b"https://example.org/kiosk" in files[1][-1]


def test_independent_scenes_search_concurrently_and_checkpoint_their_results():
    edit, plan, _, candidate, _ = setup_edit()
    other = plan.scenes[0].visual.model_copy(deep=True)
    other.brief.query = "newsstand"
    plan.scenes.append(Obj(visual=other, direction="", start_frame=60, end_frame=90))
    barrier = Barrier(2, timeout=3)

    def search(query):
        barrier.wait()
        return [
            candidate,
            Candidate(
                candidate.source.model_copy(
                    update={"page": "https://example.org/other"}
                ),
                "second",
                "other record",
            ),
        ]

    edit.job.photo_catalog.search = search
    edit.job.photo_catalog.fetch = lambda row: row.image.encode()
    files, _ = pick_photo(edit, plan)
    assert [f[0] for f in files if f[0].endswith(".photo.json")] == [
        "photo-01.photo.json",
        "photo-02.photo.json",
    ]
    chosen = edit.state["selected_photos"]
    assert set(chosen) == {"0", "1"}
    assert chosen["0"]["sha256"] != chosen["1"]["sha256"]


def test_miss_requests_a_simpler_query_and_keeps_documentary_evidence():
    edit, plan, _, candidate, _ = setup_edit()
    queries = []

    def search(q):
        queries.append(q)
        return [candidate] if q == "Riga kiosk" else []

    edit.job.photo_catalog.search = search
    edit.job.photo_catalog.browse = lambda q: []
    assert pick_photo(edit, plan)[0] == []
    assert "photo_issue" not in edit.state
    assert pick_photo(edit, plan)[0][0][0] == "photo-01.jpg"
    assert queries == ["kiosk", "Riga kiosk"]
    assert edit.state["photo_search_briefs"]["0"]["image_type"] == "documentary"


def test_missing_pinned_product_never_searches_for_a_different_product():
    edit, plan, calls, _, _ = setup_edit()
    edit.settings["product_photo_id"] = plan.scenes[0].visual.asset = "chosen"
    assert pick_photo(edit, plan)[0] == []
    pick_photo(edit, plan)
    assert not calls and edit.state["stage"] == "reference_photo_replace"


def test_legacy_replacement_keeps_timing():
    edit, plan, _, _, _ = setup_edit()
    issue = {"id": "old", "brief": plan.scenes[0].visual.brief.model_dump()}
    with pytest.raises(ValueError):
        replacement(json.dumps({"id": "stale"}), issue)
    revised = replacement(
        json.dumps(
            {
                "id": "old",
                "image_type": "illustrative",
                "cue": "new",
                "duration_seconds": 99,
            }
        ),
        issue,
    )
    assert revised["cue"] == "у киоска" and revised["duration_seconds"] == 1
    edit.state["photo_replacements"] = {"0": revised}
    assert pick_photo(edit, plan)[0][0][-1] == b"image"


def test_collection_is_first_and_binds_rights_to_unchanged_photo():
    edit, plan, calls, candidate, kb = setup_edit()
    image = Obj(
        id="local", node_id="image", name="kiosk.jpg", version=2, format="image/jpeg"
    )
    sidecar = Obj(
        id="receipt", node_id="doc", name="kiosk.photo.json", version=1, format="plain"
    )
    kb.videos.sources = lambda _: [image, sidecar]
    kb.knowledge.list = lambda _: [
        Obj(id="image", parent_id="album"),
        Obj(id="doc", parent_id="album"),
    ]
    record = {
        "file": "kiosk.jpg",
        "source": candidate.source.model_dump(),
        "sha256": hashlib.sha256(b"saved").hexdigest(),
        "allow_reel": False,
    }
    edit.asset = lambda name: (
        json.dumps(record).encode() if name == "receipt" else b"saved"
    )
    assert not collection(edit, plan.scenes[0].visual.brief, "")
    del record["source"]["page"]
    record["allow_reel"] = True
    assert pick_photo(edit, plan)[0][0][-1] == b"saved" and calls == []
    edit.state.clear()
    record["sha256"] = "0" * 64
    assert pick_photo(edit, plan)[0][0][-1] == b"image" and calls == ["catalog"]


def test_video_candidate_is_pinned_and_reused_as_moving_footage():
    edit, plan, calls, candidate, _ = setup_edit()
    candidate.mime = "video/webm"
    edit.job.reference_renderer.prepare_cutaway = lambda data, mime, frames, handle=0: (
        (b"trimmed mp4", b"middle frame")
        if (data, mime, frames) == (b"image", "video/webm", 30)
        else pytest.fail()
    )
    files, _ = pick_photo(edit, plan)
    assert files[0] == ("cutaway-01.mp4", "video", "video/mp4", b"trimmed mp4")
    pick_photo(edit, plan)
    assert calls == ["catalog"]
    assert plan.scenes[0].visual.media_type == "video"
    assert plan.scenes[0].visual.sha256 == hashlib.sha256(b"trimmed mp4").hexdigest()


def test_all_missing_cutaways_do_not_become_an_approved_text_only_sequence():
    edit, plan, _, candidate, _ = setup_edit()
    candidate.source.evidence = ""
    first = plan.scenes[0]
    plan.scenes.append(
        Obj(
            visual=first.visual.model_copy(), direction="", start_frame=60, end_frame=90
        )
    )
    for _ in range(3):
        pick_photo(edit, plan)
        assert "photo_issue" not in edit.state
    pick_photo(edit, plan)
    assert edit.video.status == "draft"
    assert edit.state["stage"] == "reference_photo_replace"
    assert len(edit.state["photo_issue"]["reasons"]) == 3
    for attempts in edit.state["photo_attempts"].values():
        assert [a["query"] for a in attempts] == ["kiosk", "Riga kiosk", "newsstand"]
        assert sum(len(a["seen"]) for a in attempts) <= 2


def test_commons_api_offers_reusable_footage_with_source_evidence():
    import httpx
    from app.infrastructure.video.photo_catalog import commons_media

    def respond(request):
        info = {
            "mime": "video/webm",
            "size": 12345,
            "url": "https://upload.wikimedia.org/example.webm",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Street",
            "extmetadata": {
                "Artist": {"value": "<a>Edison</a>"},
                "LicenseShortName": {"value": "Public domain"},
                "ImageDescription": {"value": "Paris, 1900."},
            },
        }
        row = {"title": "File:Street", "imageinfo": [info]}
        if "filetype:bitmap" in request.url.params["gsrsearch"]:
            info["extmetadata"]["LicenseShortName"]["value"] = "All rights reserved"
        return httpx.Response(200, json={"query": {"pages": {"1": row}}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        (candidate,) = commons_media(client, "Paris 1900")
    assert candidate.mime == "video/webm"
    assert (
        candidate.source.author == "Edison"
        and "Paris, 1900." in candidate.source.evidence
    )


@pytest.mark.parametrize(
    "quote,accepted", [("Aligned print", True), ("Wrong edition", False)]
)
def test_comparison_checks_the_second_source(monkeypatch, quote, accepted):
    from app.application.videos import photo_selection
    from app.application.videos.detail_motion import Box, Compare

    edit, plan, _, _, _ = setup_edit()
    visual = plan.scenes[0].visual
    visual.references = ["second"]
    visual.intent = "compare"
    edit.asset = lambda _: b"second original"
    edit.settings["sources"] = [
        {"id": "second", "name": "Aligned print", "format": "image/png"}
    ]
    motion = Compare(
        kind="compare",
        region=Box(),
        second_asset="second",
        anchor=(0.5, 0.5),
        second_anchor=(0.5, 0.5),
        transition="cut",
    )
    trial = edit.job.reference_renderer.photo_trial()
    monkeypatch.setattr(
        photo_selection,
        "fit_candidate",
        lambda *args: (motion, "Crosses coincide.", trial),
    )
    review = edit.job.model.generate

    def review_both(instruction, payload, images):
        assert json.loads(payload)["second_source"]["evidence"] == "Aligned print"
        return json.dumps(
            {
                **json.loads(review(instruction, payload, images)),
                "second_evidence_quote": quote,
            }
        )

    edit.job.model.generate = review_both
    files, _ = pick_photo(edit, plan)
    assert bool(files) == accepted
    if accepted:
        assert json.loads(files[-1][-1])["second_source"]["credit"] == "Aligned print"


def test_parallel_catalogue_calls_share_the_same_lookup():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from app.infrastructure.video.photo_catalog import EditorialPhotoCatalog

    catalog = EditorialPhotoCatalog()
    started, release = Event(), Event()
    calls = []

    def load():
        calls.append(True)
        started.set()
        assert release.wait(3)
        return ["one"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(catalog._lookup, "bitmap", "Open book", load)
        assert started.wait(3)
        b = pool.submit(catalog._lookup, "bitmap", "open  book", load)
        release.set()
        assert a.result() == b.result() == ["one"]
    assert calls == [True]


def test_timeout_persists_visited_images_before_next_query():
    edit, plan, _, candidate, _ = setup_edit()
    fetched = []

    def fetch(row):
        fetched.append(row.image)
        return b"image"

    def timeout(*args):
        raise TimeoutError

    edit.job.model.generate = timeout
    edit.job.photo_catalog.fetch = fetch
    for _ in range(2):
        pick_photo(edit, plan)
    attempts = edit.state["photo_attempts"]["0"]
    assert (
        attempts[0]["seen"]
        and attempts[0]["reason"] == "Модель не успела проверить кадр"
    )
    assert attempts[1]["query"] != attempts[0]["query"]
    assert fetched == [candidate.image]


def test_topic_lead_image_requires_a_commons_license():
    import httpx
    from app.infrastructure.video.photo_catalog import topic_image

    def respond(request):
        if request.url.host == "en.wikipedia.org":
            row = {"pageimage": "Book.jpg"}
        else:
            assert request.url.params["titles"] == "File:Book.jpg"
            row = {
                "title": "File:Book.jpg",
                "imageinfo": [
                    {
                        "mime": "image/jpeg",
                        "url": "https://upload.wikimedia.org/book.jpg",
                        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Book.jpg",
                        "extmetadata": {
                            "Artist": {"value": "Archive"},
                            "LicenseShortName": {"value": "All rights reserved"},
                        },
                    }
                ],
            }
        return httpx.Response(200, json={"query": {"pages": {"1": row}}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert not list(topic_image(client, "dictionary"))


def test_illustration_review_drops_superseded_documentary_staging():
    edit, plan, _, _, _ = setup_edit()
    plan.scenes[0].visual.brief.image_type = "illustrative"
    plan.scenes[0].direction = "Show the exact edition title"
    original = edit.job.model.generate

    def review(instruction, payload, images):
        assert "representative" in instruction
        assert json.loads(payload)["direction"] == "whole or detail crop"
        return original(instruction, payload, images)

    edit.job.model.generate = review
    assert pick_photo(edit, plan)[0][0][0] == "photo-01.jpg"


def test_image_only_rerun_releases_claim_after_checkpoint():
    from copy import deepcopy
    from datetime import UTC, datetime

    from app.application.videos.production import VideoProduction
    from app.domain.video import Video

    state = {
        "stage": "reference_draft",
        "claim": "claim",
        "pause_after_photo_search": True,
    }
    video = Obj(project_id=1, id=1, status="generating", settings={"production": state})
    video.stop_generation = lambda now: Video.stop_generation(video, now)
    locked = deepcopy(video)
    locked.settings["production"]["stage"] = "reference_photo_search"
    saved = []
    work = Obj(
        videos=Obj(get=lambda *args, **kwargs: locked, save=saved.append),
        commit=lambda: None,
    )
    VideoProduction.save_step(
        Obj(work=lambda: nullcontext(work)), video, "claim", [], 0
    )
    assert saved == [video] and video.status == "stopped" and video.ready_at is None
    assert "claim" not in state and "pause_after_photo_search" not in state
    assert datetime.fromisoformat(state["photo_search_finished_at"]) <= datetime.now(
        UTC
    )
