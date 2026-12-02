"""Turn one approved storyboard beat into its reviewed, reproducible motion layer."""

import base64

from pydantic import Field

from app.application.knowledge.animations import GeneratedAnimation
from app.application.videos.production import model_json
from app.application.videos.reference_plan import Data, LibraryGraphic
from app.domain.knowledge import InvalidNodeOperation
from app.editing_resources import editing_text


class TemplateMatch(Data):
    template_id: str | None
    example_ids: list[str] = Field(min_length=1, max_length=3)
    reason: str = Field(min_length=1, max_length=400)


class MotionReview(Data):
    approved: bool
    matches_style: bool
    observation: str = Field(min_length=1, max_length=600)


def style_previews(settings):
    """Pair each pinned animation document with its sibling movie in the same snapshot."""
    files = settings.get("editing_catalog", {}).get("files", {})
    by_document = {
        record["version"]: files[path[:-5] + ".mp4"]["version"]
        for path, record in files.items()
        if path.endswith(".json")
        and files.get(path[:-5] + ".mp4", {}).get("format") == "video/mp4"
    }
    return {
        key: by_document[item["document_version"]]
        for key, item in settings.get("animation_catalog", {}).items()
        if item.get("document_version") in by_document
    }


def produce_animation(edit, plan, scene):
    job = edit.job
    catalog = edit.settings.get("animation_catalog", {})
    cue = scene.result_frame - scene.start_frame
    frames = scene.end_frame - scene.start_frame
    brief = {
        "title": edit.video.title,
        "language": plan.language,
        "accent": plan.accent,
        "scene": scene.model_dump(exclude_none=True),
        "speech": " ".join(plan.words[i].text for i in scene.source_word_ids),
        "result_word": plan.words[scene.result_word].text,
        "duration_frames": frames,
        "local_result_frame": cue,
    }
    previews = style_previews(edit.settings)
    if not previews:
        raise InvalidNodeOperation(
            "Для анимации нужны MP4-примеры из папки «Анимации» выбранного стиля монтажа."
        )
    selection = {
        **brief,
        "templates": {
            key: {"name": item["name"], "description": item["config"]["description"]}
            for key, item in catalog.items()
        },
        "available_style_examples": list(previews),
    }
    required = min(2, len(previews))
    for attempt in range(2):
        match = model_json(
            job.model.generate,
            TemplateMatch,
            editing_text("scene.match"),
            selection,
            [],
        )
        ids = match.example_ids
        if (
            (match.template_id is None or match.template_id in catalog)
            and required <= len(set(ids)) == len(ids)
            and all(key in previews for key in ids)
        ):
            break
        if attempt:
            raise ValueError("Invalid template or style example selection")
        selection["correction"] = (
            "Select only available IDs, with distinct examples as requested."
        )
    template = match.template_id
    examples = []
    reference_images = []
    reference_movies = []
    for key in ids:
        movie = edit.asset(previews[key])
        reference_movies.append((previews[key], "video/mp4", movie))
        timestamps, strip = job.preview.motion_strip(movie)
        examples.append(
            {
                "template_id": key,
                "name": catalog[key]["name"],
                "version": previews[key],
                "frame_times_ms": timestamps,
            }
        )
        reference_images.append(base64.b64encode(strip).decode())
    payload = {
        **brief,
        "style_reference": catalog[template] if template else None,
        "style_examples": examples,
    }
    for prompt in edit.settings.get("montage_prompts") or ():
        if prompt["name"] == "Задание на движение.md":
            payload["project_motion_direction"] = edit.asset(prompt["id"]).decode()
            break
    for attempt in range(3):
        try:
            design = model_json(
                job.model.generate_edit,
                GeneratedAnimation,
                editing_text("animation.author") + editing_text("scene.animate"),
                payload,
                reference_images,
                [],
                reference_movies,
            )
            visual = LibraryGraphic(
                kind="animation",
                template_id=template or "custom",
                generated=design,
                category=scene.visual.category,
            )
            files = job.reference_renderer.animation_files(
                scene.model_copy(update={"visual": visual}),
                catalog,
                plan.accent,
                plan.language,
                style_examples=examples,
            )
            preview = next(body for name, _, _, body in files if name == "preview.mp4")
            indices = sorted({0, cue // 2, cue, frames - 1})
            samples = [
                base64.b64encode(
                    job.preview.render(preview, "video/mp4", at_ms=i * 1000 // 30)
                ).decode()
                for i in indices
            ]
            if len(set(samples)) < 2:
                raise ValueError(
                    "The sampled frames are identical. Animate the illustrated subject."
                )
            review = model_json(
                job.model.generate_edit,
                MotionReview,
                editing_text("scene.review"),
                {**brief, "style_examples": examples, "sample_frames": indices},
                [*reference_images, *samples],
                [],
                reference_movies,
            )
            if not review.approved or not review.matches_style:
                raise ValueError(review.observation)
            return files
        except (ValueError, InvalidNodeOperation) as error:
            if attempt == 2:
                raise
            payload["correction"] = str(error)[:900]
