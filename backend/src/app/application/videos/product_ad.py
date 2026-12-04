"""Plan product demonstrations against the master and checkpoint each generated shot."""

import base64
import json
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol
from uuid import UUID, uuid5

from pydantic import Field

from app.application.videos.production import ProductionError, document, model_json
from app.application.videos.reel_media import Word
from app.application.videos.reference_edit import ReferenceEdit, clock
from app.application.videos.reference_plan import (
    CaptionPhrase,
    Data,
    Decision,
    Decisions,
    DisplayNumber,
    Face,
    Index,
    build_plan,
)
from app.domain.subtitles import SubtitleStyle


class ProductVideoGenerator(Protocol):
    def submit_shot(
        self, prompt: str, opening: bytes, products: list[bytes]
    ) -> str: ...
    def collect(self, operation: str) -> bytes | None: ...


class ProductMix(Data):
    generated_video: Literal[100]


class ProductReference(Data):
    product_id: UUID
    photo_id: UUID | None


class ProductShot(Data):
    start_word: Index
    result_word: Index
    products: list[ProductReference] = Field(max_length=2)
    visible_speech: bool
    opening: str = Field(min_length=1, max_length=1400)
    movement: str = Field(min_length=1, max_length=1200)


class ProductBoard(Data):
    scenes: list[ProductShot] = Field(min_length=1, max_length=120)
    captions: list[CaptionPhrase] = Field(min_length=1)
    numbers: list[DisplayNumber] = Field(default_factory=list)

    def timeline(self, words, samples, rate, language, products):
        choices = {
            p["id"]: {f["id"] for f in p["files"] if f["format"].startswith("image/")}
            for p in products
        }
        used = set()
        decisions = []
        for shot in self.scenes:
            for ref in shot.products:
                key = str(ref.product_id)
                if (
                    key not in choices
                    or (choices[key] and str(ref.photo_id) not in choices[key])
                    or (not choices[key] and ref.photo_id)
                ):
                    raise ValueError(
                        "Choose a selected product and one of its own pinned photos"
                    )
                used.add(key)
            decisions.append(
                Decision(
                    start_word=shot.start_word,
                    result_word=shot.result_word,
                    source=", ".join(str(p.product_id) for p in shot.products)
                    or "presenter",
                    visual=Face(kind="face"),
                )
            )
        if not used or self.scenes[0].start_word != 0:
            raise ValueError("Begin at word 0 and demonstrate a selected product")
        # UGC has its own shot count. The renderer uses the same word and caption clock.
        choices_for_render = ProductCuts(
            scenes=decisions, captions=self.captions, numbers=self.numbers
        )
        return build_plan(
            choices_for_render, words, samples, rate, "product-ugc", language, set()
        )


class LocatedProductBoard(ProductBoard):
    location: str = Field(
        min_length=1,
        max_length=400,
        description="Use the filming place requested in the brief, or choose one plausible setting for the demonstration. Describe the setting, surface and direction of light in the requested language.",
    )
    location_source: Literal["brief", "inferred"]


class ProductCuts(Decisions):
    scenes: list[Decision] = Field(min_length=1, max_length=120)


class ProductAd(ReferenceEdit):
    @property
    def uses_heygen_video(self):
        return self.settings.get("product_video_model") == "heygen-video-1"

    def plan_shots(self):
        audio = self.read("narration.wav")
        words = [
            Word.model_validate(w) for w in json.loads(self.read("transcript.json"))
        ]
        products = self.settings["selected_products"]
        images = []
        facts = {}
        for product in products:
            for file in product["files"]:
                if file["format"] in ("markdown", "plain"):
                    facts[file["id"]] = self.asset(file["id"]).decode()[:20000]
                elif file["format"].startswith("image/"):
                    images.append(
                        (file["id"], self.preview(file["id"], file["format"]))
                    )
        motion = [
            s
            for s in self.settings["sources"]
            if s["format"].startswith("video/")
            and s["id"] != self.settings.get("speaker_source_id")
        ]
        for item in motion[:2]:
            for _, frame in self.job.preview.reference_frames(
                self.asset(item["id"]), item["format"]
            ):
                images.append((item["id"], frame))
        payload = {
            "brief": self.settings["brief"],
            "title": self.video.title,
            "language": self.language,
            "duration_ms": self.state["reel_ms"],
            "words": [w.model_dump() for w in words],
            "selected_products": products,
            "facts": facts,
            "image_order": [key for key, _ in images],
            "motion_references": [s["id"] for s in motion[:2]],
            "style": {
                s["name"]: self.asset(s["id"]).decode()
                for s in self.settings["montage_prompts"]
            },
        }
        for attempt in range(3):
            try:
                board = model_json(
                    self.job.model.generate_word_plan,
                    LocatedProductBoard if self.uses_heygen_video else ProductBoard,
                    payload["style"]["Правила стиля.md"],
                    payload,
                    [base64.b64encode(frame).decode() for _, frame in images],
                    compact=True,
                )
                plan = board.timeline(words, *clock(audio), self.language, products)
                break
            except ValueError as error:
                if attempt == 2:
                    raise
                payload["correction"] = str(error)[:1000]
        if subtitles := self.settings.get("subtitles"):
            plan.subtitle_style = SubtitleStyle.model_validate(subtitles["style"])
        if isinstance(board, LocatedProductBoard):
            self.state["location"] = board.location
        self.state.update(
            stage="ugc_frame",
            index=0,
            shot_count=len(board.scenes),
            face_jobs={},
            face_indices=[
                i for i, shot in enumerate(board.scenes) if shot.visible_speech
            ],
        )
        return [
            document("storyboard.json", board.model_dump()),
            document("edit-plan.json", plan.model_dump()),
        ], 0

    def preview(self, version, fmt):
        return self.job.preview.render(self.asset(version), fmt)

    def step(self):
        stage = self.state["stage"]
        if stage == "ugc_plan":
            if self.job.model is None:
                raise ProductionError(self.job.missing_model_error)
            return self.plan_shots()
        schema = LocatedProductBoard if self.uses_heygen_video else ProductBoard
        board = schema.model_validate_json(self.read("storyboard.json"))
        index = self.state["index"]
        shot = board.scenes[index]
        prefix = f"ugc-{index + 1:02d}"
        photos = [str(p.photo_id) for p in shot.products if p.photo_id]
        formats = {s["id"]: s["format"] for s in self.settings["sources"]}
        if stage == "ugc_frame":
            identity = (
                self.settings.get("presenter_photo_id")
                or self.settings["speaker_source_id"]
            )
            refs = [self.preview(identity, formats[identity])]
            if index:
                refs.append(
                    self.job.preview.render(self.read("ugc-01.png"), "image/png")
                )
            refs.extend(self.preview(photo, formats[photo]) for photo in photos)
            roles = ["presenter_identity"]
            if index:
                roles.append("setting_light_and_wardrobe")
            roles.extend("product_packaging" for _ in photos)
            framing = {"image_roles": roles, "opening_frame": shot.opening}
            if isinstance(board, LocatedProductBoard):
                framing["filming_location"] = board.location
                framing["portrait_use"] = (
                    "Use the portrait for identity. Set the scene in filming_location."
                )
            prompt = json.dumps(framing, ensure_ascii=False)
            operation = self.job.frames.submit(prompt, refs)
        elif stage == "ugc_video":
            timeline = json.loads(self.read("edit-plan.json"))
            scene = timeline["scenes"][index]
            cue = timeline["words"][shot.result_word]
            offset = max(0, cue["start_ms"] / 1000 - scene["start_frame"] / 30)
            spoken = " ".join(
                timeline["words"][i]["text"] for i in scene["source_word_ids"]
            )
            image_roles = ["opening_frame"]
            if not self.uses_heygen_video:
                image_roles.extend("product_packaging" for _ in photos)
            prompt = json.dumps(
                {
                    "image_roles": image_roles,
                    "action": shot.movement,
                    "result_at_seconds": round(offset, 2),
                    "spoken_cue": cue["text"],
                    "visible_speech": shot.visible_speech,
                    "speech": spoken,
                },
                ensure_ascii=False,
            )
            if self.uses_heygen_video:
                key = str(
                    uuid5(
                        self.video.id,
                        prefix + "-video-" + self.state.get("video_retry", ""),
                    )
                )
                operation = self.job.clips.submit(
                    prompt, self.read(prefix + ".png"), key
                )
            elif len(prompt) > 2000:
                raise ValueError("Veo shot prompt exceeds 2000 characters")
            else:
                operation = self.job.product_clips.submit_shot(
                    prompt,
                    self.read(prefix + ".png"),
                    [self.preview(photo, formats[photo]) for photo in photos],
                )
        elif stage == "ugc_sync":
            scene = json.loads(self.read("edit-plan.json"))["scenes"][index]
            excerpt = self.job.editor.narration_excerpt(
                self.read("narration.wav"),
                round(scene["start_frame"] * 1000 / 30),
                min(self.state["reel_ms"], round(scene["end_frame"] * 1000 / 30)),
            )
            operation = self.job.precision.submit(
                self.read(prefix + ".mp4"),
                excerpt,
                str(uuid5(self.video.id, prefix + self.state.get("sync_retry", ""))),
            )
        else:
            providers = {
                "ugc_collect_frame": self.job.frames,
                "ugc_collect_video": self.job.clips
                if self.uses_heygen_video
                else self.job.product_clips,
                "ugc_collect_sync": self.job.precision,
            }
            provider = providers[stage]
            body = provider.collect(self.state["operation"])
            if body is None:
                if datetime.now(UTC) - datetime.fromisoformat(
                    self.state["submitted"]
                ) > timedelta(minutes=30):
                    raise TimeoutError
                return [], 8
            self.state.pop("operation")
            frame = stage == "ugc_collect_frame"
            if not frame:
                scene = json.loads(self.read("edit-plan.json"))["scenes"][index]
                length, _ = self.job.editor.inspect(body, visual_only=True)
                if (
                    length + 34
                    < (scene["end_frame"] - scene["start_frame"]) * 1000 / 30
                ):
                    raise ProductionError("clip_rejected", reason="invalid_clip")
            if stage == "ugc_collect_video" and shot.visible_speech:
                self.state["stage"] = "ugc_sync"
            elif index + 1 == len(board.scenes):
                self.state.update(
                    index=0, stage="reference_draft" if frame else "reference_final"
                )
            else:
                self.state.update(
                    index=index + 1, stage="ugc_frame" if frame else "ugc_video"
                )
            ext = (
                ".png"
                if frame
                else "-synced.mp4"
                if stage == "ugc_collect_sync"
                else ".mp4"
            )
            return [
                (
                    prefix + ext,
                    "image" if frame else "video",
                    "image/png" if frame else "video/mp4",
                    body,
                )
            ], 0
        self.state.update(
            operation=operation,
            submitted=datetime.now(UTC).isoformat(),
            stage=stage.replace("ugc_", "ugc_collect_"),
        )
        return [], 5
