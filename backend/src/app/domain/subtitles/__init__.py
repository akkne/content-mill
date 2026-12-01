"""Font presets and the portable caption styling contract."""

import json
from importlib.resources import files
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PRESETS = {
    row["slug"]: row
    for row in json.loads(files(__package__).joinpath("catalog.json").read_text())
}
REFERENCE_ITALIC = "DejaVuSerif-Italic.ttf"
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class SubtitleStyle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    preset: str = "michelin"
    color: Color = "#FFFFFF"
    accent: Color = "#E5FF51"
    finish: Literal["outline", "shadow", "depth"] = "outline"

    @field_validator("preset")
    @classmethod
    def known_font(cls, value):
        if value not in PRESETS:
            raise ValueError("Unknown subtitle font")
        return value

    def font_names(self) -> tuple[str, ...]:
        body = PRESETS[self.preset]["font"]
        return (body, REFERENCE_ITALIC) if self.preset == "michelin" else (body,)
