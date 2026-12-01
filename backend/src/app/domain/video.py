from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from app.domain.motion import REELS, STYLES
from app.domain.video_references import reference_filename, visual_references

MOCK_SECONDS = 12
VIDEO_DURATIONS = [15, 20, 30, 40, 45, 60]
DEFAULT_EDITING_STYLE = "По сценарию"
FACTS_STYLE = "История в цифрах"
STORY_STYLE = "История через детали"
REEL_EDIT_STYLE = "Монтаж по озвучке"
EDITING_DIRECTIONS = {
    REEL_EDIT_STYLE: "Привяжи шаблоны docs/edit, четыре окна ведущего и титры к словам мастер-озвучки.",
    DEFAULT_EDITING_STYLE: "Следуй указаниям брифа и утверждённого сценария.",
    FACTS_STYLE: (
        "Открой рассказ конкретным фактом из брифа или вопросом, на который отвечает этот факт. "
        "Если выбран ведущий, дай ему произнести завязку и верни его к выводу. "
        "На ключевом числе смени портрет на зрительное объяснение: долю покажи сектором, "
        "промежуток времени — календарём, изменение — сравнением, только когда для этого есть данные. "
        "Выбери один приём на факт и дай зрителю время его прочесть. "
        "Точные числа, даты и подписи выведи средствами субтитров; оставь генерируемый фон без надписей. "
        "Сохрани единицы измерения. Используй исключительно факты и зависимости из брифа и источников. "
        "При отсутствии чисел опирайся на проверяемый факт. Титры разбей на короткие смысловые фразы; "
        "для акцента укажи в emphasis точное число с единицей или одно ключевое выражение из текста титра."
    ),
    STORY_STYLE: (
        "Начни с решения или события, из-за которого зрителю хочется узнать, что было дальше. "
        "Если в ролике есть ведущий, открой его репликой. При первом упоминании места или предмета "
        "покажи именно этот объект. Дай общий план для ориентира, затем деталь, которая объясняет "
        "поворот истории: жест, предмет, реальное действие. Выбирай детали из материалов клиента. "
        "Сохрани голос рассказчика поверх вставки. Строй склейки на смене мысли, выдержи паузу "
        "на важной детали и верни ведущего для развязки, если он выбран. "
        "Титры дели на короткие фразы по дыханию. В emphasis укажи одно точное слово из титра "
        "на смысловом повороте. Для спокойной фразы оставь поле пустым."
    ),
    "Динамичный": "Начни с действия, меняй крупность на движении и оставь финальный акцент.",
    "Детали товара": "Чередуй общий план товара, крупный план детали и показ в использовании. Дай зрителю время рассмотреть деталь.",
    "Спокойный обзор": "Веди зрителя последовательно, удерживай общие планы и сохраняй направление движения между сценами.",
}


def editing_direction(settings: dict) -> str:
    style = STYLES.get(settings.get("motion_template"))
    if reel := REELS.get(settings.get("reel_format")):
        text = reel["ru"]
        direction = text["beats"] + ". " + text["description"]
        if settings.get("short_shots"):
            return (
                direction
                + " "
                + SHORT_SHOT_DIRECTION
                + (" Референс: " + style["ru"]["description"] if style else "")
            )
        if settings.get("generated_overlays"):
            direction += " Построй цельный рассказ ведущего: сильная первая реплика, объяснение, вывод. Сохрани лицо в верхней половине кадра. Оставь нижнюю половину под отдельные прозрачные иллюстрации и титры. Снимай чистую сцену со спикером без встроенного текста и графики."
            if style:
                direction += " Визуальный референс: " + style["ru"]["description"]
            return direction
        if style:
            direction += (
                " Отдельная анимированная вставка: " + style["ru"]["description"]
            )
        if outro := STYLES.get(settings.get("outro_template")):
            direction += " Финальная вставка: " + outro["ru"]["description"]
        return direction
    if style:
        return style["ru"]["description"] + " " + style["ru"]["use"]
    return EDITING_DIRECTIONS[settings.get("editing_style", DEFAULT_EDITING_STYLE)]


SHORT_SHOT_DIRECTION = (
    "Разбей съёмку на планы по 3–4 секунды. В соседних планах смени ракурс или крупность: "
    "анфас, три четверти, через плечо, деталь рук. Сохраняй личность, одежду, ось взгляда и свет. "
    "На конкретных словах о предмете или инструменте запланируй отдельные полноэкранные "
    "GPT-анимации по 1–2 секунды на белом фоне, без аватара. Покажи одно действие и результат. "
    "Голос продолжается через обе склейки. Выбери подходящие референсы пользователя или образ из брифа. "
    "Для озвучки пиши короткие разговорные фразы, ставь смысловое ударение на глагол, число или контраст."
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


FRAGMENT_DIRECTION = (
    "Для каждого плана напиши отдельную режиссёрскую заметку примерно на 150–180 слов, включая планы, где остаётся один ведущий. "
    "Объём идёт в описание изображения и движения. Дословная реплика сохраняет свой хронометраж. "
    "Привяжи заметку к интервалу плана и словам реплики. В первом кадре укажи крупность, высоту и сторону камеры, "
    "положение героя и главного предмета относительно краёв, направление взгляда или света, место для субтитров. "
    "Опиши одно законченное действие: кто начинает, что именно сдвигается, в каком направлении и на каком слове, "
    "какая видимая деталь в конце подтверждает результат. Запиши, на чём держится последний кадр и как он стыкуется со следующим. "
    "Если в плане есть белая GPT-вставка, отведи ей конкретную часть заметки: слово входа, исходный вид предмета, "
    "подвижный и неподвижный слои, ход действия, видимый результат и слово или движение возврата на героя. "
    "Для спокойной реплики опиши, как меняются взгляд, жест или пауза. Подбирай детали по брифу и референсам; "
    "не добавляй ради объёма новые утверждения, показатели или функции продукта."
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
