"""Prepare the word-based edit, preview it, then acquire only its presenter windows."""

import hashlib
import json
import wave
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Protocol
from uuid import uuid4
from zipfile import ZipFile

from app.application.knowledge.montage import prompt_documents, style_folders
from app.application.videos.detail_motion import companions
from app.application.videos.photo_selection import pick_photo
from app.application.videos.presenter_photo import prepare_photo
from app.application.videos.production import (
    ProductionError,
    VideoProduction,
    document,
    model_json,
)
from app.application.videos.reel_media import Word
from app.application.videos.reference_plan import (
    Card,
    MotionBrief,
    ReferencePlan,
    build_plan,
    word_frame,
)
from app.application.videos.scene_animation import produce_animation, style_previews
from app.application.videos.service import edit_folders
from app.application.videos.storyboard import (
    FocusDecisions,
    StoryboardDecisions,
    storyboard,
)
from app.domain.subtitles import SubtitleStyle
from app.domain.video import Video
from app.editing_resources import editing_text


class ReferenceRenderer(Protocol):
    def prepare_cutaway(
        self, data: bytes, mime: str, frames: int, handle: int = 0
    ) -> tuple[bytes, bytes]: ...
    def photo_trial(
        self, plan, scene, data: bytes, credit: str, references: dict | None = None
    ) -> tuple[str, bytes, dict[str, bytes]]: ...
    def portrait(self, data: bytes) -> bytes: ...
    def office_photo(self, data: bytes) -> bytes: ...
    def render(
        self,
        plan: ReferencePlan,
        audio: bytes,
        images: dict[str, bytes],
        faces: dict[str, tuple[bytes, int]],
        draft: bool,
        *,
        music: tuple[dict, bytes] | None = None,
    ) -> tuple[bytes, dict]: ...
    def animation_files(
        self, scene, catalog, accent, language, *, style_examples=None
    ): ...
    def phone_review(self, film: bytes, plan: ReferencePlan) -> dict[str, bytes]: ...
    def preview(self, film: bytes) -> bytes: ...


def clock(audio):
    with wave.open(BytesIO(audio), "rb") as f:
        return f.getnframes(), f.getframerate()


def edit_archive(plan, audio, images, faces, extras=None, *, music=None):
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("edit-plan.json", plan.model_dump_json(indent=2))
        archive.writestr("narration.wav", audio)
        manifest = {"images": {}, "faces": {}}
        for index, (key, image) in enumerate(images.items()):
            filename = key if key.startswith("subtitle/") else f"images/{index}"
            manifest["images"][key] = filename
            archive.writestr(filename, image)
        if music:
            mix, track = music
            archive.writestr("music.mp3", track)
            manifest["music"] = mix
        stored = set()
        for key, (data, offset) in faces.items():
            filename = f"presenter/{hashlib.sha256(data).hexdigest()}.mp4"
            if filename not in stored:
                archive.writestr(filename, data)
                stored.add(filename)
            manifest["faces"][key] = {"file": filename, "offset_ms": offset}
        for name, data in (extras or {}).items():
            archive.writestr(name, data)
        archive.writestr("assets.json", json.dumps(manifest, indent=2))
    return output.getvalue()


class ReferenceEdit:
    def __init__(self, job: VideoProduction, video: Video):
        self.job = job
        self.video = video
        self.settings = video.settings
        self.state = video.settings["production"]

    def read(self, name):
        return self.job.artifact(self.video, name)

    def asset(self, version):
        saved = self.state.get("inputs", {}).get(version)
        if saved:
            return self.read(saved)
        fonts = (self.settings.get("subtitles") or {}).get("files", {})
        if (
            version in fonts.values()
            or version in style_previews(self.settings).values()
        ):
            return self.job.read(self.video.project_id, version, include_archived=True)[
                1
            ]
        return self.job.read(self.video.project_id, version)[1]

    def step(self):
        stage = self.state["stage"]
        if stage == "reference_source":
            vid = self.settings["speaker_source_id"]
            fmt, media = self.job.read(self.video.project_id, vid)
            source = next(s for s in self.settings["sources"] if s["id"] == vid)
            audio, length = self.job.editor.narration_track(media)
            words = self.job.reel_media.transcribe(audio, "audio/wav", self.language)
            if not words:
                raise ProductionError("no_speech")
            self.video.script = " ".join(w.text for w in words)
            self.state.update(stage="narration_timing", reel_ms=length)
            return [
                self.job.copy_input(
                    self.state.setdefault("inputs", {}), source, fmt, media
                ),
                ("narration.wav", "audio", "audio/wav", audio),
                document("recognized-words.json", [w.model_dump() for w in words]),
            ], 0
        if stage == "reference_photo_search":
            plan = ReferencePlan.model_validate_json(self.read("photo-plan.json"))
            return pick_photo(self, plan)
        if (
            stage == "reference_draft"
            and self.settings.get("montage_slug") != "product-ugc"
            and not self.settings.get("speaker_source_id")
            and self.state.get("face_indices", True)
            and "office" not in self.state
        ):
            with self.job.work() as work:
                office = self.state["office"] = prepare_photo(work, self.video)
            if office and "photo" not in office:
                self.state["stage"] = "reference_office"
                return [], 0
        if stage == "reference_office":
            office = self.state["office"]
            references = []
            for version in (self.settings["presenter_photo_id"], office.get("room")):
                if version:
                    fmt, data = self.job.read(self.video.project_id, version)
                    references.append(self.job.preview.render(data, fmt))
            prompt = self.asset(office["prompt"]).decode()
            self.state.update(
                operation=self.job.frames.submit(prompt, references),
                submitted=datetime.now(UTC).isoformat(),
                stage="collect_office",
            )
            return [], 5
        if stage == "collect_office":
            image = self.job.frames.collect(self.state["operation"])
            if image is None:
                if datetime.now(UTC) - datetime.fromisoformat(
                    self.state["submitted"]
                ) > timedelta(minutes=30):
                    raise TimeoutError
                return [], 10
            self.state.pop("operation")
            self.state["stage"] = "reference_draft"
            return [
                (
                    "presenter-office.png",
                    "image",
                    "image/png",
                    self.job.reference_renderer.office_photo(image),
                )
            ], 0
        audio = self.read("narration.wav")
        if stage == "reference_plan":
            return self.plan(audio)
        plan = ReferencePlan.model_validate_json(self.read("edit-plan.json"))
        if stage in {"reference_presenter", "reference_precision"}:
            return self.presenter(plan, audio)
        return self.render(plan, audio, stage == "reference_draft")

    @property
    def language(self):
        return "en" if self.settings["language"] == "English" else "ru"

    def plan(self, audio):
        words = [Word(**w) for w in json.loads(self.read("transcript.json"))]
        samples, rate = clock(audio)
        images = {
            s["id"]: s["name"]
            for s in self.settings["sources"]
            if s["format"].startswith("image/")
            and s["id"] != self.settings.get("presenter_photo_id")
        }
        clips = {
            s["id"]: s["name"]
            for s in self.settings["sources"]
            if s["format"].startswith("video/")
            and s["id"] != self.settings.get("speaker_source_id")
        }
        planner = self.settings.get("montage_planner")
        focus = (
            planner["schema"] == "detail"
            if planner
            else self.settings.get("montage_slug") == "focus"
        )
        payload = {
            "video_ids": clips,
            "profile": self.settings["edit_profile"],
            "language": self.language,
            "brief": self.settings["brief"],
            "beats": self.settings.get("script_beats", []),
            "title": self.video.title,
            "image_ids": images,
            **(
                {"reference_analysis": self.job.reference_notes(self.video)}
                if self.settings["edit_profile"] != "edit"
                else {}
            ),
            "product_photo_id": self.settings.get("product_photo_id"),
            "selected_products": self.settings.get("selected_products", []),
            "editorial_context": (
                planner["context"]
                if planner
                else editing_text("focus.context" if focus else "storyboard.context")
            ),
            "duration_frames": (samples * 30 + rate - 1) // rate,
            "word_columns": ["id", "text", "start_frame", "end_frame"],
            "words": [
                [i, w.text, word_frame(w.start_ms, focus), word_frame(w.end_ms, False)]
                for i, w in enumerate(words)
            ],
        }
        with self.job.work() as work:
            payload["project_context"] = asdict(
                work.repository.context(self.video.project_id)
            )
            directions = self.settings.get("montage_prompts")
            if directions is None:
                # Older orders pinned their editing documents among general sources.
                nodes = work.knowledge.list(self.video.project_id)
                prompt_nodes, _ = edit_folders(nodes)
                styles = {
                    n.id
                    for n in style_folders(nodes)
                    if str(n.id) == self.settings.get("montage_folder_id")
                    or (
                        not self.settings.get("montage_folder_id")
                        and n.folder_role == "style:michelin"
                    )
                }
                for style_id in styles:
                    prompt_nodes.update(n.id for n in prompt_documents(nodes, style_id))
                prompt_ids = {str(node) for node in prompt_nodes}
                directions = [
                    s
                    for s in self.settings["sources"]
                    if s.get("node_id") in prompt_ids
                    and s["name"]
                    in {
                        "Персонажи и сцены.md",
                        "Подбор кадров.md",
                        "Задание на движение.md",
                    }
                    and s["format"] in {"plain", "markdown"}
                ]
        if music := self.settings.get("music"):
            payload["background_music"] = {
                key: music[key] for key in ("name", "version_id", "start_ms", "volume")
            }
        subtitles = self.settings.get("subtitles")
        if subtitles:
            payload["subtitle_style"] = subtitles["style"]
        payload["editing_catalog"] = {
            k: v
            for k, v in self.settings.get("editing_catalog", {}).items()
            if k in {"effect", "transition"}
        }
        payload["project_directions"] = {
            s["name"]: self.asset(s["id"]).decode()
            for s in directions
            if s["name"]
            not in {
                "Задание на движение.md",
                "Хронометраж примера.md",
                "Рабочая папка v2.md",
                "Сохранение и ссылка.md",
                "Проверка рендера.md",
                "Монтажный лист.md",
                "Образ персонажа и одежда.md",
            }
        }
        instruction = editing_text("reference.plan") + editing_text(
            "reference.frame-positions"
        )
        if not planner:
            # Orders created before planner profiles retain their original contract.
            instruction += editing_text(
                "focus.direction" if focus else "michelin.graphics"
            )
        for attempt in range(3):
            choice = None
            try:
                choice = model_json(
                    self.job.model.generate_word_plan,
                    FocusDecisions if focus else StoryboardDecisions,
                    instruction,
                    payload,
                    [],
                    compact=True,
                )
                plan = build_plan(
                    choice,
                    words,
                    samples,
                    rate,
                    self.settings["edit_profile"],
                    self.language,
                    set(images) | set(clips),
                    choice.detail_style if focus else None,
                )
                if subtitles:
                    plan.subtitle_style = SubtitleStyle.model_validate(
                        subtitles["style"]
                    )
                for scene in plan.scenes:
                    visual = scene.visual
                    if isinstance(visual, Card):
                        if visual.motion:
                            raise ValueError(editing_text("reference.geometry"))
                        if set(visual.references) - images.keys():
                            raise ValueError("Select companion versions from image_ids")
                        spoken = " ".join(
                            words[i].text for i in scene.source_word_ids
                        ).casefold()
                        if (
                            not visual.brief
                            or visual.brief.cue.casefold() not in spoken
                        ):
                            raise ValueError(
                                "Every photo needs a complete brief and an exact cue inside its word interval"
                            )
                        visual.brief.duration_seconds = (
                            scene.end_frame - scene.start_frame
                        ) / plan.fps
                        visual.provenance = None
                        visual.sha256 = ""
                        visual.media_type = "image"
                product = self.settings.get("product_photo_id")
                if product and not any(
                    getattr(s.visual, "asset", None) == product for s in plan.scenes
                ):
                    raise ValueError(
                        "Show the selected product photo on the relevant claim"
                    )
                board = storyboard(plan, choice)
                break
            except ValueError as error:
                if attempt == 2:
                    raise
                payload["correction"] = str(error)[:800]
                if choice is not None:
                    payload["previous_plan"] = choice.model_dump(exclude_defaults=True)
        photos = any(isinstance(s.visual, Card) for s in plan.scenes)
        self.state.update(
            stage="reference_photo_search" if photos else "reference_draft",
            face_jobs={},
            face_indices=[
                i for i, s in enumerate(plan.scenes) if s.visual.kind == "face"
            ],
        )
        self.video.journal = [
            f"{s.start_frame}/30–{s.end_frame}/30 · {s.visual.kind} · {s.source}"
            for s in plan.scenes
        ]
        return [
            document(
                "storyboard-draft.json" if focus and photos else "storyboard.json",
                board,
            ),
            document(
                "photo-plan.json" if photos else "edit-plan.json", plan.model_dump()
            ),
        ], 0

    def presenter(self, plan, audio):
        precision = self.state["stage"] == "reference_precision"
        completed = (
            self.state.setdefault("precision_jobs", {})
            if precision
            else self.state["face_jobs"]
        )
        pending = next(
            (
                (i, s)
                for i, s in enumerate(plan.scenes)
                if s.visual.kind == "face" and str(i) not in completed
            ),
            None,
        )
        if pending is None:
            self.state["stage"] = (
                "reference_precision"
                if self.settings.get("post_lipsync") and not precision
                else "reference_final"
            )
            self.state.pop("face_retry", None)
            self.state.pop("retry_window", None)
            return [], 0
        idx, scene = pending
        # Photo and normalized PCM, geometry, engine and API version determine the order.
        # Caption styling and the digital crop are exclusively local.
        start = max(0, round(scene.start_frame * 1000 / 30) - 160)
        end = min(self.state["reel_ms"], round(scene.end_frame * 1000 / 30) + 160)
        clip = self.job.editor.narration_excerpt(audio, start, end)
        if precision:
            media = self.job.store.get(self.state["face_jobs"][str(idx)]["storage"])
            provider = self.job.precision
            params = {
                "engine": "heygen-lipsync-precision",
                "video_sha256": hashlib.sha256(media).hexdigest(),
            }
        else:
            media = self.job.reference_renderer.portrait(
                self.asset(
                    self.state.get("office", {}).get(
                        "photo", self.settings["presenter_photo_id"]
                    )
                )
            )
            provider = self.job.lipsync
            params = {
                "engine": "heygen-avatar-6-turbo",
                "resolution": "1080p",
                "photo_sha256": hashlib.sha256(media).hexdigest(),
            }
        if provider is None:
            raise ProductionError("heygen_key")
        params.update(request_version=1, audio_sha256=hashlib.sha256(clip).hexdigest())
        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
        receipt = {
            **params,
            "attempt": str(uuid4()),
            "submitted_at": datetime.now(UTC).isoformat(),
            "input_seconds": (end - start) / 1000,
            "billable_seconds": None,
            "cost": None,
        }
        project = self.video.project_id
        retry = (
            self.state.get("face_retry")
            if self.state.get("retry_window") == idx
            else None
        )
        with self.job.work() as work:
            submit, status, receipt, owner = work.videos.reserve_presenter(
                project, key, self.video.id, receipt, retry
            )
            work.commit()

        def update(status, **details):
            with self.job.work() as work:
                work.videos.update_presenter(
                    project, key, receipt["attempt"], status, details
                )
                work.commit()

        if submit:
            try:
                op = (
                    provider.submit(media, clip, receipt["attempt"])
                    if precision
                    else provider.submit(media, clip)
                )
            except Exception:
                update("failed")
                raise
            update("processing", operation=op)
            self.state["operation"] = op
            return [], 5
        if status == "submitting":
            if datetime.now(UTC) - datetime.fromisoformat(
                receipt["submitted_at"]
            ) < timedelta(minutes=3):
                return [], 5
            raise ProductionError("order_unconfirmed")
        if status == "failed":
            raise ProductionError("order_unconfirmed")
        if status == "processing":
            self.state["operation"] = receipt["operation"]
            try:
                result = provider.collect(receipt["operation"])
            except ProductionError as error:
                if error.code == "lipsync_failed":
                    self.state.pop("operation", None)
                    update("failed")
                raise
            if result is None:
                if datetime.now(UTC) - datetime.fromisoformat(
                    receipt["submitted_at"]
                ) > timedelta(minutes=30):
                    raise TimeoutError
                return [], 5
            length, _ = self.job.editor.inspect(result, visual_only=True)
            storage = f"projects/{project}/presenter/{key}/{receipt['attempt']}.mp4"
            self.job.store.put(storage, result, "video/mp4")
            update("ready", storage=storage, generated_seconds=length / 1000)
            return [], 0
        self.state.pop("operation", None)
        completed[str(idx)] = {
            **receipt,
            "cache_key": key,
            "status": "ready",
            "reused": owner != self.video.id
            or any(r["cache_key"] == key for r in completed.values()),
            "offset_ms": round(scene.start_frame * 1000 / 30) - start,
        }
        return [], 0

    def render(self, plan, audio, draft):
        layers = {}
        for index, scene in enumerate(plan.scenes):
            if scene.visual.kind in {"face", "photo", "reveal"}:
                continue
            prefix = f"Анимации/{index + 1:02d}-{scene.visual.kind}/"
            layer = prefix + "layer.mov"
            if layer not in self.state.get("files", {}):
                if isinstance(scene.visual, MotionBrief):
                    files = produce_animation(self, plan, scene)
                else:
                    files = self.job.reference_renderer.animation_files(
                        scene,
                        self.settings.get("animation_catalog", {}),
                        plan.accent,
                        plan.language,
                    )
                return [
                    (prefix + name, kind, fmt, body) for name, kind, fmt, body in files
                ], 0
            layers[f"animation-layer-{index}"] = layer
        images = {
            s.visual.asset: self.read(s.visual.asset)
            if s.visual.sha256
            else self.asset(s.visual.asset)
            for s in plan.scenes
            if s.visual.kind in {"photo", "reveal"}
        }
        for scene in plan.scenes:
            if isinstance(scene.visual, Card):
                for key in companions(scene.visual.motion):
                    images[key] = self.asset(key)
        images.update({key: self.read(path) for key, path in layers.items()})
        if plan.subtitle_style:
            for name, version in self.settings["subtitles"]["files"].items():
                images["subtitle/" + name] = self.asset(version)
        if photo := self.state.get("office", {}).get("photo"):
            images["presenter-office"] = self.asset(photo)
        faces = {}
        source = self.settings.get("speaker_source_id")
        if plan.profile == "product-ugc":
            shots = json.loads(self.read("storyboard.json"))["scenes"]
            for i, shot in enumerate(shots):
                prefix = f"ugc-{i + 1:02d}"
                if draft:
                    images[f"ugc-opening-{i}"] = self.read(prefix + ".png")
                else:
                    ext = "-synced.mp4" if shot["visible_speech"] else ".mp4"
                    faces[str(i)] = (self.read(prefix + ext), 0)
        elif source:
            recording = self.asset(source)
            faces = {
                str(i): (recording, round(s.start_frame * 1000 / 30))
                for i, s in enumerate(plan.scenes)
                if s.visual.kind == "face"
            }
        elif not draft and self.state.get("face_indices", True):
            windows = (
                self.state["precision_jobs"]
                if self.settings.get("post_lipsync")
                else self.state["face_jobs"]
            )
            faces = {
                i: (self.job.store.get(r["storage"]), r["offset_ms"])
                for i, r in windows.items()
            }
        music = None
        if selected := self.settings.get("music"):
            mix = {
                key: selected[key]
                for key in ("name", "version_id", "start_ms", "volume")
            }
            music = (mix, self.job.store.get(selected["storage_key"]))
        film, report = self.job.reference_renderer.render(
            plan, audio, images, faces, draft, music=music
        )
        if fallbacks := self.state.get("photo_fallbacks"):
            report["photo_fallbacks"] = [
                {"scene": int(index) + 1, "cue": cue}
                for index, cue in fallbacks.items()
            ]
        if draft:
            approve = not source or plan.profile == "product-ugc"
            self.state["stage"] = "reference_approve" if approve else "reference_final"
            if approve:
                self.video.status = "draft"
            return [
                ("edit-draft.mp4", "video", "video/mp4", film),
                document("draft-report.json", report),
            ], 0
        self.state["stage"] = "done"
        self.video.status = "ready"
        jobs = self.state["face_jobs"]
        ordered = [r for r in jobs.values() if not r["reused"]]
        precision_jobs = self.state.get("precision_jobs", {})
        ordered_precision = [r for r in precision_jobs.values() if not r["reused"]]
        report.update(
            precision_jobs=precision_jobs,
            new_lipsync_orders=len(ordered_precision),
            new_presenter_orders=len(ordered),
            billable_presenter_seconds=None if ordered else 0,
            presenter_jobs=jobs,
            generated_presenter_seconds=sum(r["generated_seconds"] for r in ordered),
            costs={
                "HeyGen": None if ordered or ordered_precision else 0,
                "TTS": 0 if source else None,
                "planner": None,
                "local_render": 0,
            },
        )
        if plan.profile == "product-ugc":
            report["generated_video_model"] = self.settings.get(
                "product_video_model", "google/veo3_fast"
            )
            report["new_lipsync_orders"] = sum(s["visible_speech"] for s in shots)
            report["costs"]["HeyGen"] = (
                None
                if report["new_lipsync_orders"]
                or report["generated_video_model"] == "heygen-video-1"
                else 0
            )
        sheets = (
            self.job.reference_renderer.phone_review(film, plan)
            if plan.detail_style
            else {}
        )
        runtime = {}
        material = (
            self.settings.get("editing_catalog", {})
            .get("files", {})
            .get("Схемы и материалы/editing-runtime.zip")
        )
        if material:
            runtime["editing-runtime.zip"] = self.asset(material["version"])
            runtime["REBUILD.txt"] = (
                "Распакуйте editing-runtime.zip рядом с edit-plan.json. Установите FFmpeg.\n"
                "python -m pip install -r requirements.txt\n"
                "python -m app.infrastructure.video.reference_render .\n"
            ).encode()
        return [
            *((name, "image", "image/jpeg", data) for name, data in sheets.items()),
            ("final.mp4", "video", "video/mp4", film),
            (
                "preview.mp4",
                "video",
                "video/mp4",
                self.job.reference_renderer.preview(film),
            ),
            document("validation.json", report),
            (
                "edit-assets.zip",
                "file",
                "application/zip",
                edit_archive(
                    plan,
                    audio,
                    images,
                    faces,
                    {
                        name: self.read(name)
                        for name in self.state["files"]
                        if name in {"photo-credits.txt", "storyboard.json"}
                        or name.endswith((".photo.json", "-trial.jpg"))
                        or (
                            name.startswith("Анимации/")
                            and not name.endswith("/layer.mov")
                        )
                    }
                    | sheets
                    | runtime,
                    music=music,
                ),
            ),
        ], 0
