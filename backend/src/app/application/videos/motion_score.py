"""A GPT-authored foreground composition. Time is normalized to the spoken cue."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Unit = Annotated[float, Field(ge=0, le=1)]
Offset = Annotated[float, Field(ge=-1200, le=1200)]


class Pose(BaseModel):
    t: Unit
    x: Offset = 0
    y: Offset = 0
    scale: float = Field(default=1, ge=0.02, le=5)
    rotation: float = Field(default=0, ge=-720, le=720)
    opacity: Unit = 1
    wipe: Unit = 1
    ease: Literal["linear", "out", "smooth"] = "out"


class MotionLayer(BaseModel):
    artwork: str = Field(min_length=1, max_length=12000)
    pivot_x: Offset = 300
    pivot_y: Offset = 180
    keys: list[Pose] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def ordered(self):
        times = [p.t for p in self.keys]
        if times != sorted(set(times)):
            raise ValueError("Keyframes must be in increasing time order")
        return self


class SoundCue(BaseModel):
    t: Unit
    kind: Literal["tap", "chime", "swish"]


class MotionScore(BaseModel):
    white_cutaway: bool = False
    layers: list[MotionLayer] = Field(min_length=2, max_length=18)
    sounds: list[SoundCue] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def animated(self):
        if not any(
            a.model_dump(exclude={"t", "ease"}) != b.model_dump(exclude={"t", "ease"})
            for layer in self.layers
            for a, b in zip(layer.keys, layer.keys[1:])
        ):
            raise ValueError("The illustration needs a visible change of pose")
        return self
