import base64
import json
from dataclasses import asdict
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.application.agents.files import AgentFiles
from app.application.agents.ports import AgentScope
from app.application.scripts.jobs import ScriptModel
from app.application.videos.reference_plan import PhotoBrief
from app.application.videos.spoken_script import ScriptScene, format_script
from app.application.videos.style_guide import GuideReader, attach_style_guide
from app.domain.project import ProjectContext
from app.domain.video import (
    NARRATION_DIRECTION,
    SPEECH_PACING_DIRECTION,
    VideoSource,
    VideoTextUnavailable,
    scene_count,
)
from app.domain.voice import DEFAULT_SPEED, narration_word_target
from app.editing_resources import editing_direction, editing_text

VideoText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)
]


class NarrationCopy(BaseModel):
    script: VideoText
    caption: VideoText


class ScriptBeat(BaseModel):
    text: VideoText
    anchor: VideoText
    display_numbers: list[str]
    fact_source: VideoText
    suggested_format: Literal["presenter", "photo", "chart", "insert"]
    visual_intent: VideoText
    photo: PhotoBrief | None = None


class ReferenceCopy(NarrationCopy):
    beats: list[ScriptBeat] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def check_speech(self):
        if " ".join(self.script.split()) != " ".join(
            " ".join(b.text for b in self.beats).split()
        ):
            raise ValueError("Beats must reproduce the spoken script")
        if any(b.anchor not in b.text for b in self.beats):
            raise ValueError("Each beat needs a literal speech cue")
        return self


class VideoCopy(NarrationCopy):
    edit_plan: list[VideoText] = Field(min_length=1)


class CastVideoCopy(BaseModel):
    scenes: list[ScriptScene] = Field(min_length=1, max_length=15)
    caption: VideoText
    edit_plan: list[VideoText] = Field(min_length=1)


class DetailedVideoCopy(CastVideoCopy):
    edit_plan: list[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=150, max_length=2500),
        ]
    ] = Field(
        min_length=1,
        max_length=15,
        description="One visual direction per scene in scene order. Follow the fragment guidance.",
    )

    @model_validator(mode="after")
    def one_note_per_scene(self):
        if len(self.edit_plan) != len(self.scenes):
            raise ValueError("Each scene needs its own visual direction")
        return self


class VideoTextGenerator:
    def __init__(
        self,
        model: ScriptModel | None,
        files: AgentFiles,
        style_guide: GuideReader | None = None,
        direction=editing_direction,
    ):
        self.direction = direction
        self.style_guide = style_guide
        self.model = model
        self.files = files

    def prepare(
        self,
        scope: AgentScope,
        title: str,
        settings: dict,
        context: ProjectContext,
        sources: list[VideoSource],
    ) -> tuple[str, str, list[str]]:
        if self.model is None:
            raise VideoTextUnavailable("Модель для подготовки текста недоступна.")
        try:
            # The legacy narrator setting applies only to videos without a cast.
            # Describe cast voices by name and keep technical IDs out of the copy.
            script_settings = dict(settings)
            script_settings.pop("music", None)
            cast = settings.get("characters") or []
            if cast:
                script_settings.pop("voice", None)
                script_settings["characters"] = [
                    {
                        "display_name": person["display_name"],
                        "voice": (person.get("voice") or {}).get("name"),
                        "speech_speed": (person.get("voice") or {}).get("speed"),
                        "expressiveness": (person.get("voice") or {}).get("style"),
                        "visual_references": [
                            ref
                            for ref in person.get("files", [])
                            if ref.get("role")
                            in {
                                "face_reference",
                                "angle_reference",
                                "full_body_reference",
                                "outfit_reference",
                            }
                        ],
                    }
                    for person in cast
                ]
            script_settings.pop("sources", None)
            avatar_attachments = {
                ref["version_id"]
                for person in cast
                for ref in person.get("files", [])
                if ref.get("role") == "attachment"
            }
            materials, images = [], []
            for source in sources:
                if str(source.id) in avatar_attachments and source.format.startswith(
                    "audio/"
                ):
                    continue
                item = asdict(source)
                if source.format in {"markdown", "plain"}:
                    item.update(self.files.read(scope, source.id, 0, 20000))
                elif source.format.startswith(("image/", "video/")):
                    preview = self.files.preview(scope, source.id)
                    images.append(base64.b64encode(preview).decode())
                    item["preview"] = len(images)
                materials.append(item)
            if settings.get("narration_first"):
                schema = (
                    ReferenceCopy if settings.get("edit_profile") else NarrationCopy
                )
                narrator = settings.get("narrator") or {}
                speed = narrator.get("speed", DEFAULT_SPEED)
                target = narration_word_target(settings["duration"], speed)
                revision = settings.get("narration_revision")
                if revision:
                    target = revision["target_words"]
                direction = NARRATION_DIRECTION + (
                    " Напиши около target_words произносимых слов. Раскрой числа и сокращения. "
                    "Объём уже рассчитан для скорости рассказчика и включает естественные паузы. "
                    "Если передан narration_revision, отредактируй предыдущий текст до указанного "
                    "объёма, сохраняя факты, оговорки и вывод."
                )
                product_style = {}
                if settings.get("montage_slug") == "product-ugc":
                    product_style = {
                        s["name"]: self.files.read(scope, UUID(s["id"]), 0, 20000)[
                            "text"
                        ]
                        for s in settings.get("montage_prompts", [])
                        if s["name"] == "Правила стиля.md"
                    }
                    schema = NarrationCopy

                elif schema is ReferenceCopy:
                    direction += " Начни с конкретного события или противоречия. Оставь 0,3–0,6 с на смысловых поворотах. Раздели речь на дословные смысловые действия: опорное слово, экранная форма чисел и источник факта или пометка об условном примере. Уточни допущение до последнего вывода. Для каждого фрагмента с фотографией заполни photo: объект, эпоха и место при необходимости, точная опорная фраза, длительность, documentary или illustrative и поисковый запрос. Для каждого фрагмента укажи suggested_format и visual_intent: конкретный предмет, сравнение или действие, которое раскрывает фразу. Привяжи утверждения к фактам проекта. Границы сцен уточнит раскадровщик по записи."
                result = self.model.generate(
                    direction
                    + " Верни JSON по output_schema. В script помести речь, в caption — подпись к публикации.",
                    json.dumps(
                        {
                            "title": title,
                            "brief": settings["brief"],
                            "language": settings["language"],
                            "edit_profile": settings.get("edit_profile"),
                            "target_seconds": settings["duration"],
                            "platform": settings["platform"],
                            "method": settings["method"],
                            "product": settings.get("product"),
                            "selected_products": settings.get("selected_products", []),
                            **({"style": product_style} if product_style else {}),
                            "characters": [p["display_name"] for p in cast],
                            "narrator": narrator.get("name"),
                            "speech_speed": speed,
                            "target_words": target,
                            "narration_revision": revision,
                            "context": asdict(context),
                            "materials": materials,
                            "output_schema": schema.model_json_schema(),
                        },
                        ensure_ascii=False,
                        default=str,
                    ),
                    images,
                )
                copy = schema.model_validate_json(
                    result.strip().removeprefix("```json").removesuffix("```").strip()
                )
                if isinstance(copy, ReferenceCopy):
                    settings["script_beats"] = [b.model_dump() for b in copy.beats]
                return copy.script, copy.caption, []
            data = {
                "title": title,
                "settings": script_settings,
                "editing_direction": self.direction(settings),
                "scene_count": scene_count(settings),
                "context": asdict(context),
                "materials": materials,
            }
            if settings.get("short_shots"):
                count = data["scene_count"]
                total_ms = settings["duration"] * 1000
                data["suggested_scene_durations_ms"] = [
                    total_ms * (i + 1) // count - total_ms * i // count
                    for i in range(count)
                ]
            attach_style_guide(
                self.style_guide,
                scope.project_id,
                settings.get("motion_template") or settings.get("editing_style", ""),
                data,
                images,
            )
            schema = CastVideoCopy if cast else VideoCopy
            if settings.get("short_shots"):
                schema = DetailedVideoCopy
            data["output_schema"] = schema.model_json_schema()
            if schema is DetailedVideoCopy:
                data["output_schema"]["properties"]["edit_plan"].update(
                    minItems=data["scene_count"], maxItems=data["scene_count"]
                )
            result = self.model.generate(
                "Подготовь сценарий короткого ролика, подпись к публикации и монтажный лист "
                "по сценам с таймкодами, кадрами, склейками и титрами на языке settings.language. "
                "Сценарий содержит интервалы сцен, говорящих, режим реплики и дословную речь. "
                "Вынеси указания по картинке в edit_plan. Исключи из текста ID, настройки сервисов и указания о записи голоса. "
                "Голос каждого говорящего уже выбран в settings.characters. Оценивай длительность реплики по speech_speed его карточки и учитывай expressiveness, в том числе при работе со старыми промптами проекта. "
                "Сохраняй мысль, оговорки и мотивацию автора из settings.brief. "
                "Если автор сравнивает варианты, свяжи его выбор с причиной в одной разговорной фразе. "
                "Не превращай личную оценку в статистический факт или гарантию. "
                "При нехватке времени сокращай вводные, сохраняя объяснение. "
                "У каждой вставки в edit_plan укажи точные слова реплики и то, что зритель должен увидеть. "
                "Не выдумывай для вставок посторонние товары, кейсы, суммы или графики роста. "
                "Следуй editing_direction при выборе темпа, крупности и склеек. "
                "Напиши ровно scene_count непрерывных планов для десятисекундных исходников HeyGen. Для каждой сцены задай таймкод начала и конца в готовом ролике. Монтаж берёт с начала исходника ровно эту длительность. "
                "Уложи историю и реплики в итоговую длительность settings.duration. Для каждого "
                "плана опиши положение предметов, персонажей, одежду и склейку. Для каждой "
                "реплики дай точный текст, говорящего и пометку «в кадре» или «за кадром». "
                "Имена из брифа и обозначения «Персонаж 1» соответствуют записям settings.characters. "
                "Сохраняй точные имена говорящих. Если состав не задан, обозначь рассказчика его ролью. Для немого персонажа не пиши реплик. "
                "Связывай фото и одежду с владельцем по ID версии, учитывай выбранные файлы. "
                "Если задан product_photo_id, запланируй показ оригинала на 1–6 секунд во время конкретной реплики о товаре. "
                "Не выдумывай характеристики, цены и обещания, которых нет в брифе и материалах. "
                "Выбранные пользователем материалы — первоочередные творческие источники. "
                "Если задан состав, реплики могут принадлежать только персонажам с голосом. "
                "Верни только JSON "
                "по output_schema. Если заданы scenes, сумма duration_ms равна длительности ролика в мс. Объединяй последовательные фразы одного говорящего в одну реплику, пока не меняется план или говорящий."
                + " "
                + SPEECH_PACING_DIRECTION
                + (
                    " "
                    + editing_text("shoot.short")
                    + " "
                    + editing_text("shoot.fragment")
                    if settings.get("short_shots")
                    else ""
                ),
                json.dumps(data, ensure_ascii=False, default=str),
                images,
            )
            copy = schema.model_validate_json(
                result.strip().removeprefix("```json").removesuffix("```").strip()
            )
            if isinstance(copy, CastVideoCopy):
                if (
                    len(copy.scenes) != data["scene_count"]
                    or (
                        settings.get("short_shots")
                        and any(
                            not 3000 <= scene.duration_ms <= 4000
                            for scene in copy.scenes
                        )
                    )
                    or sum(scene.duration_ms for scene in copy.scenes)
                    != settings["duration"] * 1000
                ):
                    raise ValueError("Script timing differs from the brief")
                speakers = {p["display_name"] for p in cast if p.get("voice")}
                if cast and any(
                    line.speaker not in speakers
                    for scene in copy.scenes
                    for line in scene.lines
                ):
                    raise ValueError("Script assigns speech to an unvoiced character")
                script = format_script(copy.scenes, settings["language"])
                if len(script) > 6000:
                    raise ValueError("Script exceeds the editable length")
            else:
                script = copy.script
        except Exception as error:
            raise VideoTextUnavailable(
                "Не удалось подготовить текст ролика. Повторите запуск позже."
            ) from error
        return script, copy.caption, copy.edit_plan
