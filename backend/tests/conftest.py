"""Use an isolated S3 catalog for application tests or verify an exported release."""

import json
import os
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from app.domain.motion import DEFAULT_STYLE
from app.domain.subtitles import FONT_FILES, REFERENCE_ITALIC
from app.infrastructure.starter_prompts.templates import BLOBS, INDEX
from app.infrastructure.storage.s3_documents import S3DocumentStore
from PIL import Image


def sample_package():
    files = {}

    def document(stage, name, body):
        path = f"prompts/{name}"
        files[path] = ("# " + body).encode()
        return {"id": name, "name": name, "path": path, "parent": stage}

    general = [
        document("Промпты/" + s, n, n)
        for s, n in [
            ("Бриф и источники", "Проверка фактов.md"),
            ("Сценарий и хуки", "Первый кадр и хук.md"),
            ("Сценарий и хуки", "Сценарий и реплики.md"),
            ("Голос", "Подготовка речи.md"),
        ]
    ]
    video = (
        Path(__file__).parents[1] / "src/app/infrastructure/examples/sample-video.mp4"
    ).read_bytes()
    styles = {}
    for slug, title, english in [
        ("michelin", "Братья Мишлен", "Michelin brothers"),
        (
            "focus",
            "Быстрый монтаж рилса с вставкой фото",
            "Fast reel edit with photo inserts",
        ),
    ]:
        docs = [
            document("Монтаж", n, n)
            for n in (
                "Монтажный лист.md",
                "Хронометраж примера.md",
                "Образ персонажа и одежда.md",
            )
        ]
        scene = document(
            "Раскадровка",
            slug + "-scenes.md",
            "visual.reuse_scene" if slug == "focus" else "Scene",
        )
        docs.append({**scene, "name": "Персонажи и сцены.md"})
        preview = f"preview/{slug}.mp4"
        files[preview] = video
        styles[slug] = {
            "slug": slug,
            "title": title,
            "english_title": english,
            "description": title,
            "english_description": english,
            "documents": docs,
            "preview": preview,
            "samples": [],
            "originals": {},
            "materials": ["materials/test.schema.json"],
        }
    files["materials/test.schema.json"] = b'{"type":"object"}'
    files["legacy/styles.json"] = json.dumps(
        [{"id": DEFAULT_STYLE, "accent": "#FF5555", "duration": 12}]
    ).encode()
    files["legacy/reels.json"] = json.dumps(
        [
            {"id": "reel-" + s, "ru": {"beats": s, "description": s}}
            for s in ("story", "pulse")
        ]
    ).encode()
    reference = (
        Path(__file__).parents[1] / "src/app/infrastructure/video/reference_fonts"
    )
    for name in set(FONT_FILES.values()) | {REFERENCE_ITALIC}:
        files["fonts/" + name] = (
            reference
            / (name if (reference / name).is_file() else "DejaVuSans-Bold.ttf")
        ).read_bytes()
    files["fonts/presets.json"] = json.dumps(
        [
            {
                "slug": slug,
                "font": filename,
                "family": slug.title(),
                "accent": f"#{i:06X}",
            }
            for i, (slug, filename) in enumerate(FONT_FILES.items())
        ]
    ).encode()
    files["fonts/licenses.txt"] = b"Test font"
    buf = BytesIO()
    Image.new("RGBA", (12, 160), (90, 110, 110, 255)).save(buf, "PNG")
    files["references/lamppost.png"] = buf.getvalue()
    for name in ("rocket", "hubble"):
        buf = BytesIO()
        Image.new("RGB", (12, 12)).save(buf, "JPEG")
        files["photos/" + name + ".jpg"] = buf.getvalue()
    for kind, slugs in {
        "animation": ["ring", "calendar"],
        "transition": ["wipe"],
        "effect": ["black_window"],
    }.items():
        for slug in slugs:
            data = {
                "slug": slug,
                "name": slug,
                "english": slug.title(),
                "code": "def draw_frame(image, frame, frames, result_frame, params):\n    ImageDraw.Draw(image).ellipse((400,650,680,950), fill='red')",
            }
            data["config"] = {
                "description": "Test",
                "frames": 75,
                "result_frame": 52,
                "params": {"first": 1, "last": 27},
            }
            files[f"presets/{kind}/{slug}.json"] = json.dumps(data).encode()
            files[f"presets/{kind}/{slug}.mp4"] = video
    return {
        "general": general,
        "styles": styles,
        "workflow": [e["path"] for e in general],
        "references": {"animation": [], "effect": [], "transition": []},
        "history": {},
    }, files


@pytest.fixture(scope="session")
def catalog_objects():
    if folder := os.getenv("MONTAGE_TEST_PACKAGE"):
        root = Path(folder)
        definition = json.loads((root / "catalog.json").read_bytes())
        files = {
            p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*")
            if p.is_file() and p != root / "catalog.json"
        }
    else:
        definition, files = sample_package()
    digests = {k: sha256(v).hexdigest() for k, v in files.items()}
    objects = {BLOBS + digests[k]: v for k, v in files.items()}
    objects[INDEX] = json.dumps({"catalog": definition, "files": digests}).encode()
    return objects


@pytest.fixture(autouse=True)
def object_catalog(monkeypatch, catalog_objects):
    monkeypatch.setattr(S3DocumentStore, "get", lambda self, key: catalog_objects[key])
    monkeypatch.setattr(
        S3DocumentStore,
        "download_url",
        lambda self, key, filename=None: "https://s3.test/" + key,
    )
    monkeypatch.setattr(
        S3DocumentStore, "get_optional", lambda self, key: catalog_objects.get(key)
    )


@pytest.fixture
def published_release():
    if not os.getenv("MONTAGE_TEST_PACKAGE"):
        pytest.skip("Checks the content of a published S3 release")
