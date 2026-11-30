import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class AnimationParams(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    description: str = Field(min_length=1, max_length=900)
    category: Literal["chart", "insert"] = "insert"
    frames: int = Field(default=75, ge=2, le=360)
    result_frame: int = Field(default=52, ge=0)
    params: dict[str, JsonValue] = Field(max_length=40)

    @model_validator(mode="after")
    def timing(self):
        if (
            self.result_frame >= self.frames
            or len(json.dumps(self.params, allow_nan=False)) > 8000
        ):
            raise ValueError("Invalid animation timing or parameters")
        return self


class AnimationSource(BaseModel):
    code: str = Field(min_length=1, max_length=64000)
    config: AnimationParams
