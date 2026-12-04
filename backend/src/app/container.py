import os
import shutil
from functools import lru_cache, partial
from pathlib import Path
from typing import cast
from uuid import UUID

import httpx

from app.application.agents.files import AgentFiles
from app.application.auth.service import AuthService
from app.application.avatars.library import AvatarLibrary
from app.application.expenses.reports import ExpenseReader
from app.application.expenses.scope import expense_scope
from app.application.knowledge.music import MusicLibrary
from app.application.knowledge.service import KnowledgeService
from app.application.model_health import ModelHealth, ModelProbe
from app.application.projects.admin import ClientAdministration
from app.application.projects.ports import PublicLinkReader
from app.application.projects.service import ProjectService
from app.application.scripts.jobs import ScriptModel, ScriptWriter
from app.application.videos.production import MontageModel, VideoProduction
from app.application.videos.service import VideoService
from app.application.videos.text import VideoTextGenerator
from app.application.voices.library import VoiceLibrary
from app.application.voices.speech import SpeechService
from app.domain.video import FACTS_STYLE, STORY_STYLE
from app.infrastructure.database.repositories.expenses import (
    ExpenseReports,
    claim_speech_receipt,
    fill_lumcoin_rates,
)
from app.infrastructure.database.repositories.public_links import resolve_links
from app.infrastructure.database.repositories.script_jobs import SqlScriptJobs
from app.infrastructure.database.repositories.speech import SqlSpeechRepository
from app.infrastructure.database.repositories.voice_library import SqlVoiceLibrary
from app.infrastructure.database.transactions.auth import SqlAlchemyAuthUnitOfWork
from app.infrastructure.database.transactions.knowledge import (
    SqlAlchemyKnowledgeUnitOfWork,
)
from app.infrastructure.database.transactions.projects import (
    SqlAlchemyProjectUnitOfWork,
)
from app.infrastructure.providers.media.heygen_avatar6 import HeyGenAvatar6
from app.infrastructure.providers.media.heygen_lipsync import HeyGenLipSync
from app.infrastructure.providers.media.heygen_video import HeyGenVideo
from app.infrastructure.providers.media.polza_media import PolzaMedia
from app.infrastructure.providers.media.polza_nano_banana import PolzaNanoBanana21
from app.infrastructure.providers.media.polza_veo_fast import PolzaVeoFast
from app.infrastructure.providers.model_health import active_probes
from app.infrastructure.providers.speech.lumean import LumeanElevenLabs
from app.infrastructure.providers.text.astra_script import AstraCli
from app.infrastructure.providers.text.claude_script import ClaudeCodeCli, ClaudeScript
from app.infrastructure.providers.text.codex_script import CodexCli, CodexScript
from app.infrastructure.providers.text.polza_opus import PolzaOpus
from app.infrastructure.providers.text.sol_script import SolCli
from app.infrastructure.security.passwords import Argon2Passwords
from app.infrastructure.security.tokens import SecureTokens
from app.infrastructure.starter_prompts.legacy_motion import montage_direction
from app.infrastructure.starter_prompts.templates import load_catalog
from app.infrastructure.storage.s3_documents import S3DocumentStore
from app.infrastructure.video.asset_preview import AssetPreview
from app.infrastructure.video.openmotion import OpenMotion
from app.infrastructure.video.photo_catalog import EditorialPhotoCatalog
from app.infrastructure.video.reel_media import ReelMediaEditor
from app.infrastructure.video.reference_render import ReferenceMedia
from app.infrastructure.video.video_edit import FFmpegEditor
from app.infrastructure.video.video_failures import describe_video_error

passwords = Argon2Passwords()
tokens = SecureTokens()


def auth_service() -> AuthService:
    return AuthService(SqlAlchemyAuthUnitOfWork, passwords, tokens)


def public_link_reader() -> PublicLinkReader:
    return resolve_links


def client_administration() -> ClientAdministration:
    return ClientAdministration(SqlAlchemyProjectUnitOfWork)


def project_service() -> ProjectService:
    return ProjectService(
        SqlAlchemyProjectUnitOfWork,
        lambda: load_catalog().starter_prompts(),
        S3DocumentStore(),
    )


def knowledge_service() -> KnowledgeService:
    return KnowledgeService(SqlAlchemyKnowledgeUnitOfWork, S3DocumentStore())


@lru_cache(maxsize=1)
def voice_catalog() -> LumeanElevenLabs:
    return LumeanElevenLabs(
        os.getenv("LUMEAN_API_KEY", "").strip(), httpx.Client(timeout=8)
    )


def voice_library() -> VoiceLibrary:
    return VoiceLibrary(SqlVoiceLibrary(), voice_catalog())


def read_style_guide(project: UUID, style: str) -> bytes | None:
    name = {FACTS_STYLE: "facts.jpg", STORY_STYLE: "story.jpg"}.get(style)
    if name:
        return S3DocumentStore().get_optional(
            f"projects/{project}/editing-guides/{name}"
        )
    return None


def montage_provider() -> str:
    return os.getenv("CONTENT_MILL_MONTAGE_PROVIDER", "codex").strip().lower()


def montage_model(models: dict[str, ScriptModel]) -> tuple[MontageModel | None, str]:
    provider = montage_provider()
    if provider == "codex":
        return cast(AstraCli | None, models.get(AstraCli.model)), "codex_unavailable"
    if provider == "polza":
        key = os.getenv("POLZA_API_KEY", "").strip()
        return PolzaOpus(key) if key else None, "polza_key"
    raise ValueError("CONTENT_MILL_MONTAGE_PROVIDER must be codex or polza")


def video_service() -> VideoService:
    models, selected = text_models()
    montage, missing = montage_model(models)
    errors = {
        "codex_unavailable": "Для монтажа подключите Codex на сервере.",
        "polza_key": "Для сборки добавьте POLZA_API_KEY на сервере.",
    }
    return VideoService(
        SqlAlchemyProjectUnitOfWork,
        VideoTextGenerator(
            models.get(selected), agent_files(), read_style_guide, montage_direction
        ),
        "" if montage else errors[missing],
        montage_template=lambda slug: load_catalog().template(slug),
        store=S3DocumentStore(),
        media_error=""
        if all(
            os.getenv(key, "").strip() for key in ("POLZA_API_KEY", "HEYGEN_API_KEY")
        )
        else "Для кадров и видеосцен подключите ключи Polza и HeyGen на сервере.",
        lipsync_available=bool(
            os.getenv("HEYGEN_API_KEY", "").strip()
            and os.getenv("LUMEAN_API_KEY", "").strip()
        ),
    )


def video_production() -> VideoProduction:
    models, selected = text_models()
    montage, missing = montage_model(models)
    api = PolzaMedia(os.getenv("POLZA_API_KEY", "").strip())
    return VideoProduction(
        SqlAlchemyProjectUnitOfWork,
        S3DocumentStore(),
        montage,
        PolzaNanoBanana21(api),
        HeyGenVideo(os.getenv("HEYGEN_API_KEY", "").strip()),
        FFmpegEditor(),
        AssetPreview(),
        voice_catalog() if os.getenv("LUMEAN_API_KEY", "").strip() else None,
        reference_renderer=ReferenceMedia(),
        photo_catalog=EditorialPhotoCatalog(),
        timing_model=cast(AstraCli | None, models.get(AstraCli.model)),
        script_generator=VideoTextGenerator(
            models.get(selected), agent_files(), read_style_guide, montage_direction
        ),
        missing_model_error=missing,
        product_clips=PolzaVeoFast(api),
        legacy_clip_result=partial(
            api.collect, limit=64 * 1024 * 1024, rejected="clip_rejected"
        ),
        reel_media=ReelMediaEditor(),
        motion=OpenMotion(os.environ.get("OPENMOTION_URL", "http://localhost:4173")),
        style_guide=read_style_guide,
        direction=montage_direction,
        precision=HeyGenLipSync(os.getenv("HEYGEN_API_KEY", "").strip()),
        lipsync=HeyGenAvatar6(os.getenv("HEYGEN_API_KEY", "").strip()),
        describe_error=describe_video_error,
    )


def music_library() -> MusicLibrary:
    return MusicLibrary(SqlAlchemyProjectUnitOfWork)


def avatar_library() -> AvatarLibrary:
    return AvatarLibrary(SqlAlchemyProjectUnitOfWork, S3DocumentStore())


def agent_files() -> AgentFiles:
    return AgentFiles(SqlAlchemyProjectUnitOfWork, S3DocumentStore(), AssetPreview())


def speech_service() -> SpeechService:
    return SpeechService(SqlSpeechRepository(), voice_catalog())


def text_models() -> tuple[dict[str, ScriptModel], str]:
    models: dict[str, ScriptModel] = {}
    providers = {
        "claude": (ClaudeScript, ClaudeCodeCli, "ANTHROPIC_API_KEY"),
        "codex": (CodexScript, AstraCli, "OPENAI_API_KEY"),
    }
    provider = os.getenv("CONTENT_MILL_SCRIPT_PROVIDER", "codex").strip().lower()
    if provider and provider not in providers:
        raise ValueError("CONTENT_MILL_SCRIPT_PROVIDER must be codex, claude or empty")
    api_models = []
    for name, (api, cli, variable) in providers.items():
        key = os.getenv(variable, "").strip()
        if key:
            models[api.model] = api(key)
            api_models.append(api.model)
            if shutil.which(name):
                models[cli.model] = cli(key)
                if name == "codex":
                    models[CodexCli.model] = CodexCli(key)
                    models[SolCli.model] = SolCli(key)
    auth_file = os.getenv("CONTENT_MILL_CODEX_AUTH_FILE")
    if auth_file and AstraCli.model not in models and shutil.which("codex"):
        path = Path(auth_file)
        if path.is_file():
            models[SolCli.model] = SolCli(auth_file=path)
            models[AstraCli.model] = AstraCli(auth_file=path)
    if provider:
        selected = providers[provider][1].model
    else:
        selected = os.getenv("CONTENT_MILL_SCRIPT_MODEL", "").strip() or next(
            iter(api_models), ""
        )
    return models, selected


def script_writer() -> ScriptWriter:
    models, selected = text_models()
    return ScriptWriter(
        SqlAlchemyProjectUnitOfWork, agent_files(), SqlScriptJobs(), models, selected
    )


def expense_reports() -> ExpenseReader:
    return ExpenseReports()


def reconcile_speech_expense() -> bool:
    if not os.getenv("LUMEAN_API_KEY", "").strip():
        return False
    converted = fill_lumcoin_rates(voice_catalog().usd_quote)
    entry = claim_speech_receipt()
    if entry is None:
        return converted
    owner, order = entry
    with expense_scope("speech", owner=owner):
        voice_catalog().order_receipt(order)
    return True


def current_model_probes() -> list[ModelProbe]:
    models, selected = text_models()
    return active_probes(models, selected, montage_provider() == "polza")


@lru_cache(maxsize=1)
def model_health() -> ModelHealth:
    return ModelHealth(current_model_probes)


def animation_library():
    from app.application.knowledge.animations import AnimationLibrary
    from app.infrastructure.animations.renderer import render_animation
    from app.infrastructure.database.repositories.editing_catalog import animation_entry

    models, _ = text_models()
    return AnimationLibrary(
        SqlAlchemyProjectUnitOfWork,
        S3DocumentStore(),
        models.get(AstraCli.model),
        agent_files(),
        render_animation,
        animation_entry,
    )
