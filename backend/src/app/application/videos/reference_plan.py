"""Word-indexed editorial decisions and the versioned, offline frame timeline."""

import json
from itertools import pairwise
from math import floor
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.application.videos.animation_types import AnimationSource
from app.application.videos.detail_motion import (
    DetailStyle,
    Motion,
    Technique,
    companions,
)
from app.application.videos.reel_media import Word
from app.domain.subtitles import SubtitleStyle

FPS = 30
Profile = Literal["edit", "numbers", "story", "product-ugc"]
Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=110)
]
Index = Annotated[int, Field(ge=0)]
Points = Annotated[
    list[Annotated[float, Field(ge=0, le=1)]], Field(min_length=2, max_length=200)
]


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Face(Data):
    kind: Literal["face"]
    caption_height: float = Field(default=0.5, ge=0.45, le=0.75)
    crop: Literal["medium", "close"] = "medium"


class PhotoBrief(Data):
    subject: Label
    era: Label | None = None
    place: Label | None = None
    cue: Label
    duration_seconds: float = Field(gt=0, le=3600)
    image_type: Literal["documentary", "illustrative"]
    query: Label


class PhotoSource(Data):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=800)
    page: str | None = Field(
        default=None, max_length=2000, pattern=r"^https?://[^/\s]+"
    )
    author: str = Field(min_length=1, max_length=600)
    terms: str = Field(min_length=1, max_length=500)
    license_url: str = Field(default="", max_length=1500)
    credit: str = Field(min_length=1, max_length=800)
    evidence: str = Field(min_length=1, max_length=12000)


Coordinate = Annotated[float, Field(ge=-2, le=3)]
Polygon = Annotated[
    list[tuple[Coordinate, Coordinate]], Field(min_length=3, max_length=24)
]


class MovingMask(Data):
    start: Polygon
    end: Polygon

    @model_validator(mode="after")
    def matching_vertices(self):
        if len(self.start) != len(self.end):
            raise ValueError("Use matching vertices for the opening and closing masks")
        return self


class Transition(Data):
    version: Literal[1, 2, 3] = 1
    kind: Literal["swipe", "zoom_in", "zoom_out", "wipe", "dissolve", "custom"]
    mask: MovingMask | None = None
    frames: int = Field(default=10, ge=2, le=30)

    @model_validator(mode="after")
    def fast_duration(self):
        if (self.kind == "custom") != bool(self.mask):
            raise ValueError("Supply a generated mask for a custom cut")
        if self.version == 3 and self.frames > 10:
            raise ValueError("Use 2–10 frames for a fast transition")
        return self


class Card(Data):
    transition: Transition | None = None
    kind: Literal["photo", "reveal"]
    asset: str = ""
    media_type: Literal["image", "video"] = "image"
    brief: PhotoBrief | None = None
    provenance: PhotoSource | None = None
    sha256: str = ""
    intent: Technique | None = None
    motion: Motion | None = None
    references: list[Label] = Field(default_factory=list, max_length=2)
    reuse_scene: int | None = Field(default=None, ge=1)
    motion_start: Index = 0  # local frame, relative to the first visible frame
    photo_window: bool | None = None
    artwork: bool = False  # a standalone graphic supplied as a raster original
    framing: Literal["whole", "detail"] = "whole"


class Statement(Data):
    kind: Literal["statement"]
    title: Label
    detail: Label | None = None


class Share(Data):
    kind: Literal["share"]
    percent: float = Field(ge=0, le=100)


class Calendar(Data):
    kind: Literal["calendar"]
    header: Label
    first: int = Field(ge=1, le=31)
    last: int = Field(ge=1, le=31)


class Money(Data):
    kind: Literal["money"]
    first: int = Field(gt=0, le=10**15)
    last: int = Field(gt=0, le=10**15)
    prefix: str = Field(max_length=10)


class Age(Data):
    kind: Literal["age"]
    first: int
    last: int
    units: tuple[Label, Label, Label]


class Paths(Data):
    kind: Literal["paths"]
    path1: Points
    path2: Points
    unit: Label
    period: Label


class Rate(Data):
    kind: Literal["rate"]
    phase: Literal["sample", "hour", "day"]
    samples: int = Field(gt=0, le=1000)
    minutes: int = Field(gt=0, le=1440)
    hours: int = Field(gt=0, le=24)


class MotionBrief(Data):
    kind: Literal["motion_brief"]
    category: Literal["chart", "insert"]
    subject: Label
    opening: str = Field(min_length=1, max_length=400)
    action: str = Field(min_length=1, max_length=400)
    result: str = Field(min_length=1, max_length=400)


class LibraryGraphic(Data):
    kind: Literal["animation"]
    template_id: str = Field(min_length=1, max_length=40)
    generated: AnimationSource | None = None
    params_json: str = Field(default="{}", max_length=8000)
    category: Literal["chart", "insert"] = "insert"

    def parameters(self, defaults):
        changes = json.loads(self.params_json)
        if not isinstance(changes, dict) or changes.keys() - defaults.keys():
            raise ValueError("Use only the template's declared parameters")
        for k, value in changes.items():
            sample = defaults[k]
            if type(value) is not type(sample) and not (
                type(value) in (int, float) and type(sample) in (int, float)
            ):
                raise ValueError("Keep the parameter types of the selected animation")
        return {**defaults, **changes}


Visual = Annotated[
    LibraryGraphic
    | MotionBrief
    | Face
    | Card
    | Statement
    | Share
    | Calendar
    | Money
    | Age
    | Paths
    | Rate,
    Field(discriminator="kind"),
]


class Decision(Data):
    sequence: Label | None = None
    return_reveal: Label | None = None
    start_word: Index
    offset_frames: int = Field(default=0, ge=-24, le=24)
    result_word: Index
    visual: Visual
    source: Label  # material, brief, recording or explicitly hypothetical example


class CaptionPhrase(Data):
    first: Index
    last: Index
    accent_word: Index | None = None


class DisplayNumber(Data):
    first: Index
    last: Index
    text: str = Field(min_length=1, max_length=35, pattern=r".*\d.*")


class Decisions(Data):
    scenes: list[Decision] = Field(min_length=7, max_length=80)
    captions: list[CaptionPhrase] = Field(min_length=1)
    numbers: list[DisplayNumber] = Field(default_factory=list)


class Scene(Decision):
    direction: str | None = Field(default=None, max_length=900)
    start_frame: Index
    end_frame: Index
    result_frame: Index
    source_word_ids: list[Index]


def transition_handle(scenes: list[Scene], index: int) -> int:
    """Extra outgoing video frames available while the next cutaway is opening."""
    if index + 1 < len(scenes):
        incoming = scenes[index + 1].visual
        if isinstance(incoming, Card) and incoming.transition:
            return min(incoming.transition.frames, 10)
    return 0


class ReferencePlan(Data):
    subtitle_style: SubtitleStyle | None = None
    schema_version: Literal[1] = 1
    template_version: Literal[1, 2, 3, 4] = 1
    detail_style: DetailStyle | None = None
    profile: Profile
    fps: Literal[30] = 30
    width: Literal[1080] = 1080
    height: Literal[1920] = 1920
    accent: str = Field(default="#E5FF51", pattern=r"^#[0-9A-Fa-f]{6}$")
    language: Literal["ru", "en"]
    samples: int = Field(gt=0)
    sample_rate: int = Field(gt=0)
    words: list[Word] = Field(min_length=1)
    scenes: list[Scene]
    captions: list[CaptionPhrase]
    numbers: list[DisplayNumber]

    @property
    def frames(self):
        return (self.samples * FPS + self.sample_rate - 1) // self.sample_rate

    @model_validator(mode="after")
    def validate_edit(self):
        if self.template_version == 4 and self.detail_style is None:
            raise ValueError("A fast Focus edit requires its detail style")
        previous = 0
        for word in self.words:
            if (
                not previous
                <= word.start_ms
                < word.end_ms
                <= self.samples * 1000 / self.sample_rate + 1
            ):
                raise ValueError("Words must follow the recording clock")
            previous = word.end_ms
        cursor = 0
        for c in self.captions:
            if (
                not cursor == c.first <= c.last < len(self.words)
                or c.last - c.first > 6
            ):
                raise ValueError("Cover every word with ordered short caption groups")
            if c.accent_word is not None and not c.first <= c.accent_word <= c.last:
                raise ValueError("Accent outside caption")
            cursor = c.last + 1
        if cursor != len(self.words):
            raise ValueError("Caption coverage incomplete")
        previous = -1
        for n in self.numbers:
            if not previous < n.first <= n.last or not any(
                c.first <= n.first <= n.last <= c.last for c in self.captions
            ):
                raise ValueError("Number spelling spans caption boundaries")
            previous = n.last
        cursor = 0
        face_frames = face_count = 0
        if self.profile == "numbers" and not any(
            isinstance(s.visual, (Age, Calendar, Share, Rate, Money, Paths))
            or (isinstance(s.visual, MotionBrief) and s.visual.category == "chart")
            for s in self.scenes
        ):
            raise ValueError(
                "Illustrate at least one quantity with the numeric templates"
            )
        if self.profile == "story" and not any(
            isinstance(s.visual, Card) for s in self.scenes
        ):
            raise ValueError("Illustrate the story with an approved project photo")
        if self.profile == "edit" and not any(
            isinstance(
                s.visual,
                (
                    MotionBrief,
                    LibraryGraphic,
                    Card,
                    Age,
                    Calendar,
                    Share,
                    Rate,
                    Money,
                    Paths,
                ),
            )
            for s in self.scenes
        ):
            raise ValueError("Choose an edit template that illustrates the script")
        for index, scene in enumerate(self.scenes):
            if isinstance(scene.visual, Card) and scene.visual.transition:
                if self.template_version < 3 and self.profile != "edit":
                    raise ValueError(
                        "Choose photographic transitions within the Focus style"
                    )
                end = scene.start_frame + scene.visual.transition.frames - 1
                if not index or not isinstance(self.scenes[index - 1].visual, Card):
                    raise ValueError(
                        "A transition joins two adjacent photo or video cutaways"
                    )
                if end > scene.result_frame:
                    raise ValueError(
                        "Finish the transition by the incoming result word"
                    )
            if not cursor == scene.start_frame <= scene.result_frame < scene.end_frame:
                raise ValueError(
                    "Scenes must cover the timeline in whole consecutive frames"
                )
            if not 0 <= scene.start_word <= scene.result_word < len(self.words):
                raise ValueError("Invalid scene word indices")
            expected_words = [
                i
                for i, w in enumerate(self.words)
                if w.start_ms * FPS < scene.end_frame * 1000
                and w.end_ms * FPS > cursor * 1000
            ]
            if scene.source_word_ids != expected_words:
                raise ValueError(
                    "Scene word IDs must match words heard in that interval"
                )
            if (
                scene.visual.kind in {"money", "age", "calendar", "share", "rate"}
                and scene.end_frame
                - max(
                    scene.result_frame,
                    round(self.words[scene.result_word].end_ms * FPS / 1000),
                )
                < 12
            ):
                raise ValueError("Hold the numeric result for at least 12 frames")
            if isinstance(scene.visual, Card) and (
                scene.visual.intent or scene.visual.motion
            ):
                if not self.detail_style or scene.visual.media_type != "image":
                    raise ValueError(
                        "Source-space motion requires a still in the Focus style"
                    )
                motion = scene.visual.motion
                if motion and motion.kind == "zoom" and motion.pace == "slow":
                    duration = scene.result_frame - cursor - scene.visual.motion_start
                    if not 60 <= duration <= 120:
                        raise ValueError(
                            "A slow push takes 60–120 frames before the result word"
                        )
                if scene.result_frame != floor(
                    self.words[scene.result_word].start_ms * FPS / 1000
                ):
                    raise ValueError("The result must land on its master word")
                if (
                    scene.visual.motion_start > scene.result_frame - cursor
                    or scene.end_frame - scene.result_frame < 12
                ):
                    raise ValueError(
                        "Leave time for the motion and at least 12 frames to see its result"
                    )
            if scene.visual.kind == "face":
                face_frames += scene.end_frame - cursor
                face_count += 1
            if (
                isinstance(scene.visual, Calendar)
                and scene.visual.last < scene.visual.first
            ):
                raise ValueError("Calendar runs backwards")
            cursor = scene.end_frame
        if cursor != self.frames or not self.scenes:
            raise ValueError("Cover the entire master")
        if self.profile == "product-ugc":
            if face_count != len(self.scenes) or any(
                s.end_frame - s.start_frame > 8 * FPS
                or s.result_word not in s.source_word_ids
                for s in self.scenes
            ):
                raise ValueError(
                    "Use full-screen video shots up to eight seconds with the result word inside each shot"
                )
            return self
        if self.template_version == 2 and self.detail_style and not face_count:
            # Archived voice-only effect studies predate presenter-led Focus orders.
            return self
        if face_count != 4 or not 0.18 <= face_frames / self.frames <= 0.30:
            raise ValueError(
                "Use four presenter windows totalling 18–30% of the recording"
            )
        if (
            self.scenes[0].visual.kind != "face"
            or self.scenes[-1].visual.kind != "face"
            or any(
                a.visual.kind == b.visual.kind == "face"
                for a, b in pairwise(self.scenes)
            )
        ):
            raise ValueError(
                "Open and close on the presenter and separate all four windows"
            )
        return self


def word_frame(milliseconds: int, focus: bool) -> int:
    frames = milliseconds * FPS / 1000
    return floor(frames) if focus else round(frames)


def build_plan(
    decisions: Decisions,
    words: list[Word],
    samples: int,
    rate: int,
    profile: Profile,
    language: str,
    assets: set[str],
    detail_style: DetailStyle | None = None,
):
    frames = (samples * FPS + rate - 1) // rate
    if any(
        s.start_word >= len(words) or s.result_word >= len(words)
        for s in decisions.scenes
    ):
        raise ValueError("Unknown word index")
    focus = detail_style is not None
    boundaries = [
        word_frame(words[s.start_word].start_ms, focus) + s.offset_frames
        for s in decisions.scenes
    ]
    boundaries[0] = 0
    scenes = []
    for decision, (start, end) in zip(
        decisions.scenes, pairwise([*boundaries, frames]), strict=True
    ):
        visual = decision.visual
        if detail_style and isinstance(visual, Card) and visual.photo_window is None:
            visual = visual.model_copy(update={"photo_window": True})
            decision = decision.model_copy(update={"visual": visual})
        if (
            isinstance(visual, Card)
            and visual.asset not in assets
            and (visual.asset or not visual.brief)
        ):
            raise ValueError("Use only an approved image version")
        if (
            isinstance(visual, Card)
            and (set(visual.references) | set(companions(visual.motion))) - assets
        ):
            raise ValueError("Use only pinned companion images")
        if (
            isinstance(visual, Card)
            and visual.reuse_scene
            and (
                visual.reuse_scene > len(scenes)
                or not decision.return_reveal
                or not isinstance(scenes[visual.reuse_scene - 1].visual, Card)
            )
        ):
            raise ValueError(
                "For a return, name an earlier image scene and the new information"
            )
        result = max(start, word_frame(words[decision.result_word].start_ms, focus))
        scenes.append(
            Scene(
                **decision.model_dump(),
                start_frame=start,
                end_frame=end,
                result_frame=result,
                source_word_ids=[
                    i
                    for i, w in enumerate(words)
                    if w.start_ms * FPS < end * 1000 and w.end_ms * FPS > start * 1000
                ],
            )
        )
    return ReferencePlan(
        template_version=4 if detail_style else 2,
        detail_style=detail_style,
        accent=detail_style.accent if detail_style else "#E5FF51",
        profile=profile,
        language=language,
        samples=samples,
        sample_rate=rate,
        words=words,
        scenes=scenes,
        captions=decisions.captions,
        numbers=decisions.numbers,
    )
