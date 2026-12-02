"""Resolve editing instructions when an operation runs against the published S3 catalog."""

import json
from functools import lru_cache
from hashlib import sha256

from app.domain.knowledge import DocumentStorageError
from app.domain.video import DEFAULT_EDITING_STYLE
from app.infrastructure.starter_prompts.templates import BLOBS, load_catalog

RUNTIME_KEYS = frozenset(
    (
        "animation.analyze-reference",
        "animation.author",
        "focus.context",
        "focus.direction",
        "michelin.graphics",
        "motion.author",
        "motion.white-author",
        "narration.alignment",
        "photos.detail-fit",
        "photos.illustration-review",
        "photos.motion-review",
        "photos.retry",
        "photos.review",
        "production.edit",
        "production.tools",
        "reel.plan",
        "reel.reference-design",
        "reel.select",
        "reel.still-review",
        "reel.white-plan",
        "reference.frame-positions",
        "reference.geometry",
        "reference.plan",
        "references.analyze",
        "references.apply",
        "scene.animate",
        "scene.match",
        "scene.review",
        "shoot.fragment",
        "shoot.overlays",
        "shoot.short",
        "storyboard.clean-plate",
        "storyboard.context",
        "storyboard.narrated",
        "storyboard.plan",
        "storyboard.presenter",
        "storyboard.short-shot",
        "style-guide.read",
        "style.directions",
    )
)


@lru_cache(maxsize=4)
def _load_instructions(store_digest):
    from app.infrastructure.storage.s3_documents import S3DocumentStore

    body = S3DocumentStore().get(BLOBS + store_digest)
    if sha256(body).hexdigest() != store_digest:
        raise DocumentStorageError("Не совпала контрольная сумма монтажных инструкций")
    return json.loads(body)


def editing_text(key):
    catalog = load_catalog()
    return _load_instructions(catalog.files["runtime/instructions.json"])[key]


def editing_direction(settings: dict, *, style=None, reel=None, outro=None) -> str:
    if reel:
        text = reel["ru"]
        direction = text["beats"] + ". " + text["description"]
        if settings.get("short_shots"):
            return (
                direction
                + " "
                + editing_text("shoot.short")
                + (" Референс: " + style["ru"]["description"] if style else "")
            )
        if settings.get("generated_overlays"):
            direction += editing_text("shoot.overlays")
            if style:
                direction += " Визуальный референс: " + style["ru"]["description"]
            return direction
        if style:
            direction += (
                " Отдельная анимированная вставка: " + style["ru"]["description"]
            )
        if outro:
            direction += " Финальная вставка: " + outro["ru"]["description"]
        return direction
    if style:
        return style["ru"]["description"] + " " + style["ru"]["use"]
    return editing_text("style.directions")[
        settings.get("editing_style", DEFAULT_EDITING_STYLE)
    ]
