"""Turn one approved storyboard beat into its reviewed, reproducible motion layer."""

import base64

from pydantic import Field

from app.application.knowledge.animations import AUTHOR, GeneratedAnimation
from app.application.videos.production import model_json
from app.application.videos.reference_plan import Data, LibraryGraphic
from app.domain.knowledge import InvalidNodeOperation


class TemplateMatch(Data):
    template_id: str | None
    reason: str = Field(min_length=1, max_length=400)


class MotionReview(Data):
    approved: bool
    observation: str = Field(min_length=1, max_length=600)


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
    generate = job.model.generate
    match = None
    if catalog:
        selection = {
            **brief,
            "templates": {
                key: {
                    "name": item["name"],
                    "description": item["config"]["description"],
                }
                for key, item in catalog.items()
            },
        }
        for attempt in range(2):
            match = model_json(
                generate,
                TemplateMatch,
                "Match the approved physical action and visual subject to a template. "
                "Return null for template_id when the motion would need a different mechanism. "
                "A title card cannot illustrate an action. Preserve the storyboard idea.",
                selection,
                [],
            )
            if match.template_id is None or match.template_id in catalog:
                break
            if attempt:
                raise ValueError("Unknown animation template in match")
            selection["correction"] = "Choose an ID from templates or null."
    template = match.template_id if match else None
    payload = {**brief, "style_reference": catalog[template] if template else None}
    for prompt in edit.settings.get("montage_prompts") or ():
        if prompt["name"] == "Задание на движение.md":
            payload["project_motion_direction"] = edit.asset(prompt["id"]).decode()
            break
    for attempt in range(3):
        try:
            design = model_json(
                generate,
                GeneratedAnimation,
                AUTHOR
                + " Implement the exact storyboard action. When style_reference is present, "
                "adapt its Python source to this scene. Otherwise draw original artwork. "
                "Animate the subject itself. Text labels may support the action. "
                "The frame argument is already local. Reveal on local_result_frame and hold. "
                "Use the language of the reel for all visible text.",
                payload,
                [],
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
                generate,
                MotionReview,
                "Inspect the actual rendered frames in order against the approved brief. "
                "Approve only when a legible illustrated object visibly changes state, "
                "the result lands on the cue, and stays readable at the end. Reject "
                "a static card or moving lettering alone. Describe any needed correction.",
                {**brief, "sample_frames": indices},
                samples,
            )
            if not review.approved:
                raise ValueError(review.observation)
            return files
        except (ValueError, InvalidNodeOperation) as error:
            if attempt == 2:
                raise
            payload["correction"] = str(error)[:900]
