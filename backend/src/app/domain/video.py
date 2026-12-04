from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from app.domain.video_references import reference_filename, visual_references

MOCK_SECONDS = 12
VIDEO_DURATIONS = [15, 20, 30, 40, 45, 60]
DEFAULT_EDITING_STYLE = "По сценарию"
FACTS_STYLE = "История в цифрах"
STORY_STYLE = "История через детали"
REEL_EDIT_STYLE = "Монтаж по озвучке"
EDITING_STYLES = (
    "Монтаж по озвучке",
    "По сценарию",
    "История в цифрах",
    "История через детали",
    "Динамичный",
    "Детали товара",
    "Спокойный обзор",
)


NARRATION_DIRECTION = (
    "Напиши связный текст, который один рассказчик произнесёт целиком за одну запись. "
    "Сохрани конкретные факты, ход мысли и вывод из брифа. Верни только произносимую речь "
    "на запрошенном языке. Таймкоды, планы, имена перед репликами и монтажные указания "
    "появятся на следующих этапах и в текст для синтеза не входят. "
    "Указания в приложенных материалах о разбиении на клипы относятся к последующему монтажу."
)


SPEECH_PACING_DIRECTION = (
    "Для ролика с озвучкой сначала напиши речь от первого до последнего кадра, затем разложи её по планам. "
    "Оцени каждый интервал и весь ролик по произносимым словам, раскрыв числа и сокращения. "
    "Для плотного рилса с короткими русскими словами при скорости ElevenLabs 1,2× начни с 10 слов "
    "за 3 секунды, 13–14 за 4 секунды, 66–70 за 20 секунд. Это ориентир до озвучки. "
    "Короткий хук сразу продолжи пояснением в том же плане. "
    "Если известна длительность образца того же голоса на выбранной скорости, возьми его фактический темп. "
    "Учти скорость конкретного говорящего, язык, длину слов и естественные паузы. "
    "В одном плане уместны две короткие фразы или часть более длинного предложения. "
    "Начинай следующую мысль сразу, даже если картинка ещё держится. Привяжи склейку и вставку к словам. "
    "Если реплика заканчивается рано, добавь шаг объяснения из брифа или перенеси часть следующей мысли. "
    "Если речь выходит за интервал, сократи формулировку или распредели слова между соседними планами. "
    "Сохрани вдохи, заданные брифом паузы и немые сцены. Для исходной записи следуй её таймкодам."
)


def scene_count(settings: dict) -> int:
    if settings.get("narration_first") and (
        length := settings.get("production", {}).get("reel_ms")
    ):
        return (length + 3999) // 4000
    seconds = 4 if settings.get("short_shots") else 8
    return (settings["duration"] + seconds - 1) // seconds


@dataclass
class Video:
    id: UUID
    project_id: UUID
    title: str
    status: str
    settings: dict
    script: str
    caption: str
    journal: list[str]
    created_at: datetime
    ready_at: datetime | None = None

    generation_started_at: datetime | None = None
    generation_finished_at: datetime | None = None

    public_id: str = ""

    def stop_generation(self, now: datetime) -> None:
        state = self.settings.get("production", {})
        state.pop("claim", None)
        state.pop("stop_requested", None)
        self.status = "stopped"
        self.ready_at = None
        self.generation_finished_at = now

    def needs_order_check(self) -> bool:
        state = self.settings.get("production", {})
        failure = state.get("failure", {})
        return (
            self.status == "failed"
            and state.get("stage")
            in {
                "ugc_frame",
                "ugc_video",
                "ugc_sync",
                "reference_office",
                "reference_presenter",
                "reference_precision",
                "precision",
                "narration",
                "frame",
                "submit",
                "sync",
                "overlay_design",
                "overlay_animate",
            }
            and not state.get("operation")
            and failure.get("stage") == state["stage"]
            and failure.get("reason") in {"network", "timeout", "order_unconfirmed"}
        )

    def progress(self) -> int:
        state = self.settings.get("production")
        if state and self.status in ("generating", "failed", "stopped"):
            stage = state["stage"]
            if stage.startswith("ugc_"):
                if stage == "ugc_plan":
                    return 22
                frame = stage.endswith("frame")
                return (25 if frame else 45) + (12 if frame else 48) * state.get(
                    "index", 0
                ) // max(1, state.get("shot_count", 1))
            overlays = self.settings.get("generated_overlays")
            if self.settings.get("edit_profile") and stage.startswith("reference_"):
                return {
                    "reference_source": 4,
                    "reference_analysis": 12,
                    "reference_plan": 22,
                    "reference_photo_search": 30,
                    "reference_draft": 38,
                    "reference_presenter": 45 + 5 * len(state.get("face_jobs", {})),
                    "reference_precision": 66
                    + 6 * len(state.get("precision_jobs", {})),
                    "reference_final": 95,
                }.get(stage, 40)
            if stage == "reference_analysis":
                refs = visual_references(self.settings)
                files = state.get("files", {})
                done = sum(reference_filename(ref["id"]) in files for ref in refs)
                start, span = (
                    (62, 3) if self.settings.get("speaker_source_id") else (5, 10)
                )
                return start + span * done // max(1, len(refs))
            if stage == "storyboard":
                return 15
            if stage in ("render", "reel_export"):
                return 96
            if stage == "edit":
                return 90 if not overlays or state.get("silent_edit") else 55
            if overlays:
                if stage.startswith("reel_motion_"):
                    return 68 + (
                        26 * state.get("overlay_index", 0)
                        + (13 if stage == "reel_motion_render" else 0)
                    ) // max(1, state.get("overlay_count", 1))
                if stage in (
                    "overlay_design",
                    "collect_overlay_design",
                    "overlay_animate",
                    "collect_overlay_animation",
                ):
                    base = 68 if "design" in stage else 81
                    return base + 13 * state.get("overlay_index", 0) // max(
                        1, state.get("overlay_count", 1)
                    )
                reel_stages = {
                    "reel_source": 5,
                    "reel_select": 35,
                    "reel_captions": 60,
                    "reel_plan": 65,
                }
                if stage in reel_stages:
                    return reel_stages[stage]
            if stage in {"narration", "collect_narration", "narration_timing"}:
                return {"narration": 3, "collect_narration": 4, "narration_timing": 5}[
                    stage
                ]
            if stage == "script":
                return 2
            # Each scene starts with a frame and finishes with a clip or dubbed audio.
            part = {"frame": 0, "collect_frame": 1, "submit": 2, "collect": 3}.get(
                stage, 3
            )
            count = scene_count(self.settings)
            scene_end = 55 if overlays else 90
            units = 4 * state.get("index", 0) + part
            return min(scene_end, 20 + (scene_end - 20) * units // (4 * count))
        if not self.ready_at or self.status != "generating":
            return 100
        remaining = (self.ready_at - datetime.now(UTC)).total_seconds()
        return max(0, min(99, int(100 * (1 - remaining / MOCK_SECONDS))))


@dataclass(frozen=True)
class VideoSource:
    id: UUID
    name: str
    version: int
    node_id: UUID
    format: str


class VideoNotFound(Exception):
    pass


class InvalidVideo(ValueError):
    pass


class VideoTextUnavailable(Exception):
    pass
