"""Editorial brief shared by the screenwriter, storyboard planner and scene agents."""

from math import isclose
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.application.videos.detail_motion import DetailStyle
from app.application.videos.reference_plan import (
    Card,
    Data,
    Decision,
    Decisions,
    Face,
    MotionBrief,
    ReferencePlan,
)

DEFAULT_MIX = {"presenter": 25, "photo": 50, "chart": 10, "insert": 15}
FORMAT = {
    "face": "presenter",
    "photo": "photo",
    "reveal": "photo",
    "share": "chart",
    "paths": "chart",
    "rate": "chart",
    "age": "insert",
    "calendar": "insert",
    "money": "insert",
    "statement": "insert",
}


class ScreenTime(Data):
    presenter: int = Field(ge=18, le=30)
    photo: int = Field(ge=0, le=100)
    chart: int = Field(ge=0, le=100)
    insert: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def whole_recording(self):
        if not isclose(sum(self.model_dump().values()), 100, abs_tol=1e-9, rel_tol=0):
            raise ValueError("Target screen-time percentages must total 100")
        return self


class DirectedScene(Decision):
    visual: Annotated[Face | Card | MotionBrief, Field(discriminator="kind")]
    direction: str = Field(min_length=1, max_length=900)


class StoryboardDecisions(Decisions):
    target_percent: ScreenTime
    mix_reason: str = Field(min_length=1, max_length=600)
    scenes: list[DirectedScene] = Field(min_length=7, max_length=80)


class FocusScreenTime(ScreenTime):
    presenter: Literal[25]
    photo: float = Field(ge=41.67, le=41.67)
    chart: float = Field(ge=0, le=33.33, multiple_of=0.01)
    insert: float = Field(ge=0, le=33.33, multiple_of=0.01)


class FocusDecisions(StoryboardDecisions):
    target_percent: FocusScreenTime
    detail_style: DetailStyle


def storyboard(plan: ReferencePlan, choice: StoryboardDecisions):
    frames = dict.fromkeys(DEFAULT_MIX, 0)
    tasks = []
    for i, scene in enumerate(plan.scenes):
        category = (
            scene.visual.category
            if scene.visual.kind in {"animation", "motion_brief"}
            else FORMAT[scene.visual.kind]
        )
        frames[category] += scene.end_frame - scene.start_frame
        tasks.append(
            {
                "scene": i + 1,
                "format": category,
                "executor": {
                    "presenter": "presenter_editor",
                    "photo": "photo_editor",
                    "chart": "motion_agent",
                    "insert": "motion_agent",
                }[category]
                if not isinstance(scene.visual, Card)
                else "photo_editor",
                "speech": " ".join(plan.words[j].text for j in scene.source_word_ids),
                "result_cue": plan.words[scene.result_word].text,
                **scene.model_dump(exclude_none=True),
            }
        )
    actual = {k: round(100 * v / plan.frames, 2) for k, v in frames.items()}
    target = choice.target_percent.model_dump()
    if isinstance(choice, StoryboardDecisions):
        budget = target["chart"] + target["insert"]
        # One readable beat per ~2.5 s of graphic time at the standard mix.
        expected = round(plan.frames * budget / (100 * plan.fps * 2.5))
        actual_graphics = (frames["chart"] + frames["insert"]) * 100 / plan.frames
        if abs(actual_graphics - budget) > 5:
            raise ValueError(
                f"Graphic time is {actual_graphics:.1f}%, target {budget}%"
            )
        graphics = [s for s in plan.scenes if isinstance(s.visual, MotionBrief)]
        if len(graphics) < expected:
            raise ValueError(
                f"Distribute the graphic time over at least {expected} distinct animated beats"
            )
        for scene in graphics:
            if (
                scene.result_frame - scene.start_frame < 6
                or scene.end_frame - scene.result_frame < 6
            ):
                raise ValueError(
                    "Allow at least six frames for the action and six for the resolved pose"
                )
    for category, percent in target.items():
        if abs(actual[category] - percent) > 5 or bool(percent) != bool(
            frames[category]
        ):
            raise ValueError(
                f"Target {target}, measured {actual}. Revise cuts or explain and "
                "choose targets within 5 percentage points of the timed scenes."
            )
    return {
        "schema_version": 1,
        "fps": plan.fps,
        "width": plan.width,
        "height": plan.height,
        "language": plan.language,
        "duration_frames": plan.frames,
        **(
            {"detail_style": plan.detail_style.model_dump()}
            if isinstance(choice, FocusDecisions)
            else {}
        ),
        "target_percent": target,
        "actual_percent": actual,
        "format_frames": frames,
        "mix_reason": choice.mix_reason,
        "scenes": tasks,
        "captions": [c.model_dump() for c in plan.captions],
        "numbers": [n.model_dump() for n in plan.numbers],
        "words": [w.model_dump() for w in plan.words],
    }
