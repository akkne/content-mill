import json
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from app.application.agents.ports import AgentScope
from app.application.expenses.scope import expense_scope
from app.application.knowledge.montage import (
    install_materials,
    install_template,
    prompt_documents,
    style_folders,
)
from app.application.knowledge.music import pin_music
from app.application.knowledge.style_library import library_snapshot
from app.application.knowledge.subtitles import subtitle_snapshot
from app.application.projects.ports import ProjectUnitOfWorkFactory
from app.application.videos.cancellation import INTERRUPTIBLE_STAGES
from app.application.videos.cast import cast_options, narrator_voice, resolve_cast
from app.application.videos.presenter_photo import approve_photo
from app.application.videos.products import (
    check_product_ad,
    pin_products,
    product_catalog,
)
from app.application.videos.references import planning_stage
from app.domain.project import ProjectContext, ProjectNotFound
from app.domain.video import (
    EDITING_STYLES,
    MOCK_SECONDS,
    REEL_EDIT_STYLE,
    VIDEO_DURATIONS,
    InvalidVideo,
    Video,
    VideoNotFound,
    VideoSource,
    VideoTextUnavailable,
)

OPTIONS = {
    "method": [
        "Проблема → решение",
        "Доказательство",
        "Обучение",
        "Мнение",
        "История",
        "Оффер",
    ],
    "platform": ["Instagram Reels", "YouTube Shorts", "VK Клипы", "Telegram", "TikTok"],
    "duration": VIDEO_DURATIONS,
    "editing_style": [REEL_EDIT_STYLE],
    "language": ["Русский", "English"],
}


def source_record(s):
    return {
        "id": str(s.id),
        "name": s.name,
        "version": s.version,
        "node_id": str(s.node_id),
        "format": s.format,
    }


def edit_folders(nodes):
    by_id = {node.id: node for node in nodes}
    prompts, ignored = set(), set()
    for node in nodes:
        item = node
        while item:
            if item.folder_role == "montage" or (item.folder_role or "").startswith(
                "style:"
            ):
                ignored.add(node.id)
                break
            if (item.description or "").startswith("openmotion:") or (
                item.parent_id is None and item.name in {"Референсы", "Формулы роликов"}
            ):
                ignored.add(node.id)
                break
            if item.parent_id is None and item.name == "Промпты":
                prompts.add(node.id)
            item = by_id.get(item.parent_id)
    return prompts, ignored


def edit_materials(nodes, library, selected):
    """Pin current project instructions and exclude former style references."""
    prompt_nodes, ignored = edit_folders(nodes)
    prompts = {}
    for version in library:
        if version.node_id in prompt_nodes and version.format in ("plain", "markdown"):
            old = prompts.get(version.node_id)
            if not old or old.version < version.version:
                prompts[version.node_id] = version
    return [v for v in selected if v.node_id not in ignored | prompts.keys()] + list(
        prompts.values()
    )


def pin_montage(settings, nodes, library, repo, store):
    folders = style_folders(nodes)
    selected = settings.get("montage_folder_id")
    if selected is None and len(folders) == 1:
        selected = folders[0].id
    if selected is None:
        return
    folder = next((n for n in folders if str(n.id) == str(selected)), None)
    if not folder:
        raise InvalidVideo("Выберите шаблон монтажа из текущего проекта.")
    documents = {n.id for n in prompt_documents(nodes, folder.id)}
    latest = {}
    for version in library:
        if version.node_id in documents and (
            version.node_id not in latest
            or version.version > latest[version.node_id].version
        ):
            latest[version.node_id] = version
    settings["montage_folder_id"] = str(folder.id)
    settings["subtitles"] = subtitle_snapshot(repo, store, nodes, folder.id)
    presets = library_snapshot(repo, store, nodes, folder)
    settings["animation_catalog"] = presets.pop("animation", {})
    settings["editing_catalog"] = presets
    settings["montage_slug"] = folder.folder_role.removeprefix("style:")
    settings["montage_title"] = folder.name
    settings["montage_english_title"] = folder.english_name
    settings["montage_prompts"] = [source_record(v) for v in latest.values()]


def prepare_draft(work, video, store):
    project = video.project_id
    video.settings.update(
        edit_profile="edit", post_lipsync=True, editing_style=REEL_EDIT_STYLE
    )
    for key in (
        "reel_format",
        "motion_template",
        "outro_template",
        "heygen_lipsync",
        "short_shots",
        "generated_overlays",
    ):
        video.settings.pop(key, None)
    nodes = work.knowledge.list(project)
    selected = work.videos.sources(
        project, [UUID(s["id"]) for s in video.settings.get("sources", [])]
    )
    library = work.videos.sources(project)
    pin_montage(video.settings, nodes, library, work.knowledge, store)
    video.settings["sources"] = [
        source_record(s) for s in edit_materials(nodes, library, selected)
    ]
    if not video.settings.get("speaker_source_id"):
        video.settings["narration_first"] = True


class VideoGenerator(Protocol):
    def prepare(
        self,
        scope: AgentScope,
        title: str,
        settings: dict,
        context: ProjectContext,
        sources: list[VideoSource],
    ) -> tuple[str, str, list[str]]: ...


class VideoService:
    def __init__(
        self,
        work: ProjectUnitOfWorkFactory,
        generator: VideoGenerator,
        assembly_error: str = "",
        *,
        montage_template,
        store,
        media_error: str = "",
        lipsync_available: bool = False,
    ):
        self.montage_template = montage_template
        self.store = store
        self.media_error = media_error
        self.work = work
        self.generator = generator
        self.assembly_error = assembly_error
        self.lipsync_available = lipsync_available

    def ensure_order_template(self, work, project, owner, settings, cleanup):
        if not work.knowledge.owns_project(project, owner):
            raise ProjectNotFound
        nodes = work.knowledge.list(project)
        folders = style_folders(nodes)
        if selected := settings.get("montage_folder_id"):
            folders = [f for f in folders if str(f.id) == str(selected)]
            if not folders:
                raise InvalidVideo("Выберите шаблон монтажа из текущего проекта.")
        if len(folders) > 1:
            raise InvalidVideo("Выберите шаблон монтажа из текущего проекта.")
        template = self.montage_template(
            folders[0].folder_role.removeprefix("style:") if folders else "michelin"
        )
        folder = (
            folders[0]
            if folders
            else install_template(
                project,
                template,
                work.knowledge,
                self.store,
                cleanup,
            )
        )
        if folders:
            install_materials(
                folder,
                nodes,
                template,
                work.knowledge,
                self.store,
                cleanup,
            )
        if planner := template.style.get("planner"):
            settings["montage_planner"] = planner
        settings["montage_folder_id"] = str(folder.id)

    def check_assembly(self, settings):
        error = self.assembly_error or (
            self.media_error
            if not settings.get("speaker_source_id")
            and not settings.get("edit_profile")
            else ""
        )
        if error:
            raise VideoTextUnavailable(error)

    def create(
        self,
        owner: UUID,
        project: UUID,
        title: str,
        settings: dict,
        sources: list[UUID],
        assemble: bool,
        creation_id: UUID | None = None,
    ) -> Video:
        with self.work() as work, ExitStack() as cleanup:
            current = work.repository.get_owned(project, owner)
            if not current:
                raise ProjectNotFound
            if assemble and creation_id:
                existing = work.videos.get(project, creation_id, lock=False)
                if existing:
                    return existing
            context = work.repository.context(project)
            settings = {
                "editing_style": current.video_style,
                "duration": current.video_duration,
                **settings,
            }
            if settings["editing_style"] not in EDITING_STYLES:
                raise InvalidVideo("Проверьте параметры ролика")
            settings["editing_style"] = REEL_EDIT_STYLE
            settings["edit_profile"] = "edit"
            settings["post_lipsync"] = True
            for key in (
                "reel_format",
                "motion_template",
                "outro_template",
                "heygen_lipsync",
            ):
                settings.pop(key, None)
            if assemble:
                self.check_assembly(settings)
            if any(
                settings.get(key) not in choices for key, choices in OPTIONS.items()
            ):
                raise InvalidVideo("Проверьте параметры ролика")
            if settings["product"] and settings["product"] not in {
                p.name for p in context.products
            }:
                raise InvalidVideo("Выберите товар из текущего проекта")
            pin_music(work, project, settings)
            voice = settings.get("voice")
            if voice and voice != "Без озвучки":
                voices = work.videos.voices(project)
                if voice not in voices:
                    raise InvalidVideo("Выберите голос, назначенный этому проекту.")
                settings["library_voice_id"] = voice
                settings["voice"] = voices[voice]
            materials = work.videos.sources(project, sources)
            if {item.id for item in materials} != set(sources):
                raise InvalidVideo("Один из источников недоступен в проекте")
            if assemble:
                self.ensure_order_template(work, project, owner, settings, cleanup)
            nodes = work.knowledge.list(project)
            library = work.videos.sources(project)
            pin_montage(settings, nodes, library, work.knowledge, self.store)
            if settings.get("montage_slug") == "product-ugc":
                settings["product_video_model"] = "heygen-video-1"
            materials = pin_products(settings, nodes, library, materials)
            check_product_ad(settings)
            materials = edit_materials(nodes, library, materials)
            speaker = settings.get("speaker_source_id")
            if speaker:
                if not (
                    settings.get("reel_format") or settings.get("edit_profile")
                ) or not any(
                    s.id == speaker and s.format in {"video/mp4", "video/webm"}
                    for s in materials
                ):
                    raise InvalidVideo(
                        "Выберите видеозапись спикера из материалов ролика."
                    )
                if settings.get("characters") or settings.get("heygen_lipsync"):
                    raise InvalidVideo(
                        "Для записи спикера используется исходный голос."
                    )
                settings["speaker_source_id"] = str(speaker)
            photo = settings.get("product_photo_id")
            if photo is not None:
                if not any(
                    s.id == photo
                    and s.format in {"image/jpeg", "image/png", "image/webp"}
                    for s in materials
                ):
                    raise InvalidVideo("Выберите фото товара из материалов ролика.")
                settings["product_photo_id"] = str(photo)
            if settings.get("characters"):
                settings["characters"] = resolve_cast(
                    settings["characters"],
                    work.knowledge.list(project),
                    materials,
                    work.videos.voice_deliveries(project),
                )
            selected_voice = settings.pop("narrator_id", None)
            if not speaker:
                settings["narration_first"] = True
                if voice and voice != "Без озвучки" and not selected_voice:
                    selected_voice = next(
                        (
                            n.id
                            for n in work.knowledge.list(project)
                            if str(n.library_voice_id) == voice
                            and n.elevenlabs_voice_id
                        ),
                        None,
                    )
                settings["narrator"] = (
                    narrator_voice(work, project, str(selected_voice))
                    if selected_voice
                    else next(
                        (
                            p["voice"]
                            for p in settings.get("characters", [])
                            if p["voice"]
                        ),
                        None,
                    )
                )
                if assemble and not settings["narrator"]:
                    raise InvalidVideo("Выберите голос рассказчика из проекта.")
            if settings.get("edit_profile"):
                portrait = settings.get("presenter_photo_id")
                if not portrait and not speaker:
                    faces = [
                        UUID(f["version_id"])
                        for c in settings.get("characters", [])
                        for f in c["files"]
                        if f["role"] == "face_reference"
                    ]
                    if len(faces) == 1:
                        portrait = faces[0]
                if portrait and not any(
                    s.id == portrait and s.format.startswith("image/")
                    for s in materials
                ):
                    raise InvalidVideo(
                        "Выберите портрет ведущего из материалов ролика."
                    )
                if portrait and photo == portrait:
                    raise InvalidVideo("Выберите отдельное фото товара.")
                if portrait:
                    settings["presenter_photo_id"] = str(portrait)
                if assemble and not speaker and not portrait:
                    raise InvalidVideo(
                        "Выберите портрет ведущего или запись."
                        if settings.get("montage_slug") == "product-ugc"
                        else "Для четырёх окон ведущего выберите его портрет или запись."
                    )
            settings = {
                **settings,
                "sources": [source_record(s) for s in materials],
            }
            video_id = creation_id if assemble and creation_id else uuid4()
            if speaker or assemble:
                script, caption, journal = "", title, []
            else:
                with expense_scope(
                    "script", owner=owner, project=project, video=video_id
                ):
                    script, caption, journal = self.generator.prepare(
                        AgentScope(project, owner),
                        title,
                        settings,
                        context,
                        materials,
                    )
            video = Video(
                video_id,
                project,
                title,
                "generating" if assemble else "draft",
                settings,
                script,
                caption,
                journal,
                datetime.now(UTC),
            )
            if assemble:
                video.settings["production"] = {
                    "stage": "reference_source"
                    if speaker and settings.get("edit_profile")
                    else "reel_source"
                    if settings.get("speaker_source_id")
                    else "script"
                }
                video.ready_at = video.created_at
                video.generation_started_at = video.created_at
            if not work.videos.insert(video):
                existing = work.videos.get(project, video.id, lock=False)
                if not existing:
                    raise InvalidVideo(
                        "Не удалось создать ролик с этим идентификатором"
                    )
                return existing
            work.commit()
            cleanup.pop_all()
            return video

    def workspace(self, owner: UUID, project: UUID, status: str, query: str):
        with self.work() as work:
            current = work.repository.get_owned(project, owner)
            if not current:
                raise ProjectNotFound
            work.videos.finish_due(project)
            items = work.videos.list_videos(project, status, query)
            work.commit()
            return {"project": current.name, "items": items}

    def options(self, owner: UUID, project: UUID):
        with self.work() as work:
            current = work.repository.get_owned(project, owner)
            if not current:
                raise ProjectNotFound
            context = work.repository.context(project)
            nodes = work.knowledge.list(project)
            versions = work.videos.sources(project)
            _, ignored = edit_folders(nodes)
            by_id = {n.id: n for n in nodes}

            def source_labels(node_id):
                parts = []
                character, consent = None, False
                node = by_id.get(node_id)
                parent_id = node.parent_id if node else None
                while node:
                    parts.append(node.name)
                    if node.folder_role == "avatar":
                        character = node.id
                    if node.folder_role == "consent":
                        consent = True
                    node = by_id.get(node.parent_id)
                return {
                    "path": "/".join(reversed(parts)),
                    "character_id": character if not consent else None,
                    "node_id": node_id,
                    "parent_id": parent_id,
                }

            return {
                "project": current.name,
                "options": OPTIONS,
                "montages": [
                    {
                        "id": n.id,
                        "name": n.name,
                        "english": n.english_name,
                        "slug": n.folder_role.removeprefix("style:"),
                    }
                    for n in style_folders(nodes)
                ],
                "defaults": {
                    "duration": current.video_duration,
                    "editing_style": REEL_EDIT_STYLE,
                },
                "lipsync_available": self.lipsync_available,
                "voices": work.videos.voices(project),
                **cast_options(nodes),
                "folders": [
                    {"id": n.id, "parent_id": n.parent_id, "name": n.name}
                    for n in nodes
                    if n.kind == "folder" and n.id not in ignored
                ],
                "knowledge_products": [
                    {
                        "id": p["id"],
                        "name": p["name"],
                        "versions": [str(v.id) for v in p["versions"]],
                    }
                    for p in product_catalog(nodes, versions)
                ],
                "products": [p.name for p in context.products],
                "sources": [
                    {
                        "id": s.id,
                        "name": s.name,
                        "version": s.version,
                        "format": s.format,
                        **source_labels(s.node_id),
                        "selected": s.id in context.source_version_ids,
                    }
                    for s in versions
                    if s.node_id not in ignored
                ],
            }

    def detail(
        self,
        owner: UUID,
        project: UUID,
        video_id: UUID,
        action: str = "view",
        value: str = "",
    ) -> Video:
        with self.work() as work, ExitStack() as cleanup:
            if not work.repository.get_owned(project, owner):
                raise ProjectNotFound
            work.videos.finish_due(project)
            video = work.videos.get(project, video_id, lock=action != "view")
            if not video:
                raise VideoNotFound
            if action == "view":
                work.commit()
                return video
            if action == "stop" and video.status == "stopped":
                return video
            if video.status == "generating" and action not in ("duplicate", "stop"):
                raise InvalidVideo("Действие недоступно для этого ролика")
            if action == "delete":
                work.videos.delete(video)
            else:
                if action == "stop" and video.status == "generating":
                    state = video.settings.get("production", {})
                    if (
                        state.get("claim")
                        and state["stage"] not in INTERRUPTIBLE_STAGES
                    ):
                        state["stop_requested"] = True
                    else:
                        video.stop_generation(datetime.now(UTC))
                elif (
                    action == "script"
                    and not video.settings.get("speaker_source_id")
                    and video.settings.get("production", {}).get("stage")
                    not in {"reference_approve", "reference_photo_replace"}
                    and (video.status == "draft" or "production" not in video.settings)
                ):
                    if video.script != value:
                        video.journal = []
                        video.settings.pop("script_beats", None)
                    video.script = value
                elif (
                    action == "replace_photo"
                    and video.status == "draft"
                    and video.settings.get("production", {}).get("stage")
                    == "reference_photo_replace"
                ):
                    from app.application.videos.photo_selection import replacement

                    state = video.settings["production"]
                    issue = state["photo_issue"]
                    try:
                        updated = replacement(value, issue)
                    except (ValueError, TypeError, KeyError) as error:
                        raise InvalidVideo(
                            "Проверьте задание на замену фотографии."
                        ) from error
                    state.setdefault("photo_replacements", {})[str(issue["scene"])] = (
                        updated
                    )
                    for key in ("photo_search_briefs", "photo_attempts"):
                        state.get(key, {}).pop(str(issue["scene"]), None)
                    state.pop("photo_issue")
                    state["stage"] = "reference_photo_search"
                    video.status = "generating"
                    video.ready_at = datetime.now(UTC)
                elif action == "caption":
                    video.caption = value
                elif action == "assemble" and video.status == "stopped":
                    video.status = "generating"
                    video.ready_at = datetime.now(UTC)
                    if "production" not in video.settings:
                        video.ready_at += timedelta(seconds=MOCK_SECONDS)
                elif action == "assemble" and video.status in ("draft", "failed"):
                    if (
                        video.settings.get("production", {}).get("stage")
                        == "reference_photo_replace"
                    ):
                        raise InvalidVideo("Сначала замените задание на фотографию.")
                    if not video.settings.get("production"):
                        self.ensure_order_template(
                            work, project, owner, video.settings, cleanup
                        )
                        prepare_draft(work, video, self.store)
                        if value.startswith("{"):
                            try:
                                selection = json.loads(value)
                                chosen = UUID(selection["portrait"])
                                value = selection.get("voice") or ""
                                sources = work.videos.sources(project, [chosen])
                                if not sources or not sources[0].format.startswith(
                                    "image/"
                                ):
                                    raise ValueError
                                video.settings["presenter_photo_id"] = str(chosen)
                                if not any(
                                    s["id"] == str(chosen)
                                    for s in video.settings["sources"]
                                ):
                                    video.settings["sources"].append(
                                        source_record(sources[0])
                                    )
                            except (
                                ValueError,
                                AttributeError,
                                KeyError,
                                TypeError,
                            ) as exc:
                                raise InvalidVideo(
                                    "Выберите портрет ведущего из материалов ролика."
                                ) from exc
                    if video.settings.get("edit_profile") == "edit" and not (
                        video.settings.get("presenter_photo_id")
                        or video.settings.get("speaker_source_id")
                    ):
                        raise InvalidVideo(
                            "Выберите портрет ведущего или запись."
                            if video.settings.get("montage_slug") == "product-ugc"
                            else "Для четырёх окон ведущего выберите его портрет или запись."
                        )
                    check_product_ad(video.settings)
                    self.check_assembly(video.settings)
                    if video.settings.get("narration_first") and not video.settings.get(
                        "narrator"
                    ):
                        video.settings["narrator"] = narrator_voice(
                            work, project, value
                        )
                    if (
                        video.settings.get("narration_first")
                        and not video.script.strip()
                        and video.status == "draft"
                    ):
                        raise InvalidVideo("Для озвучки нужен текст сценария.")
                    if (
                        video.needs_order_check()
                        and value != "new_order"
                        and video.settings["production"]["stage"]
                        not in {"overlay_design", "overlay_animate"}
                    ):
                        raise InvalidVideo(
                            "Проверьте заказ у провайдера перед новой отправкой."
                        )
                    video.status = "generating"
                    state = video.settings.setdefault(
                        "production",
                        {
                            "stage": "reference_source"
                            if video.settings.get("speaker_source_id")
                            and video.settings.get("edit_profile")
                            else "reel_source"
                            if video.settings.get("speaker_source_id")
                            else "narration"
                            if video.settings.get("narration_first")
                            else planning_stage(video.settings)
                        },
                    )
                    if state["stage"] == "reference_approve":
                        if (
                            state.get("face_indices", True)
                            and not self.lipsync_available
                        ):
                            raise InvalidVideo(
                                "Для генерации окон ведущего подключите HeyGen и озвучку."
                            )
                        video.settings["post_lipsync"] = True
                        if photo := state.get("office", {}).get("photo"):
                            approve_photo(work, project, photo)
                        state["stage"] = (
                            "ugc_video"
                            if video.settings.get("montage_slug") == "product-ugc"
                            else "reference_presenter"
                            if state.get("face_indices", True)
                            else "reference_final"
                        )
                    if (
                        state["stage"] in {"reference_presenter", "reference_precision"}
                        and value == "new_order"
                    ):
                        completed = (
                            state.get("precision_jobs", {})
                            if state["stage"] == "reference_precision"
                            else state["face_jobs"]
                        )
                        state.update(
                            face_retry=str(uuid4()),
                            retry_window=next(
                                (
                                    i
                                    for i in state["face_indices"]
                                    if str(i) not in completed
                                ),
                                None,
                            ),
                        )
                    if state["stage"] == "ugc_video" and value == "new_order":
                        state["video_retry"] = str(uuid4())
                    if state["stage"] == "ugc_sync" and value == "new_order":
                        state["sync_retry"] = str(uuid4())
                    state.pop("error", None)
                    if state.get("motion_export") and state.get("failure", {}).get(
                        "terminal"
                    ):
                        state["retry_motion_export"] = True
                    if state["stage"] == "narration" and value == "new_order":
                        state.pop("narration_request", None)
                    state.pop("failure", None)
                    video.ready_at = datetime.now(UTC)
                elif action == "duplicate":
                    video.ready_at = None
                    video.id = uuid4()
                    video.generation_started_at = video.generation_finished_at = None
                    video.title = f"{video.title[:170]} · вариант"
                    video.created_at = datetime.now(UTC)
                    video.status = "draft"
                    video.settings.pop("production", None)
                    video.settings.pop("publication", None)
                    prepare_draft(work, video, self.store)
                elif action in ("publish", "schedule") and video.status in (
                    "ready",
                    "planned",
                ):
                    if action == "schedule":
                        try:
                            when = datetime.fromisoformat(value)
                            if when.utcoffset() is None or when <= datetime.now(UTC):
                                raise ValueError
                        except ValueError as error:
                            raise InvalidVideo(
                                "Выберите дату и время в будущем"
                            ) from error
                    video.settings["publication"] = (
                        value if action == "schedule" else datetime.now(UTC).isoformat()
                    )
                    video.status = "planned" if action == "schedule" else "published"
                else:
                    raise InvalidVideo("Действие недоступно для этого ролика")
                if video.status == "generating":
                    video.generation_started_at = (
                        video.generation_started_at or datetime.now(UTC)
                    )
                    video.generation_finished_at = None
                work.videos.save(video)
            work.commit()
            cleanup.pop_all()
            return video
