"""Font presets and the portable caption styling contract."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Stable font identifiers used by stored subtitle settings and offline renders.
FONT_FILES = {
    "michelin": "DejaVuSans-Bold.ttf",
    "roboto": "Roboto[wdth,wght].ttf",
    "opensans": "OpenSans[wdth,wght].ttf",
    "inter": "Inter[opsz,wght].ttf",
    "montserrat": "Montserrat[wght].ttf",
    "robotocondensed": "RobotoCondensed[wght].ttf",
    "arimo": "Arimo[wght].ttf",
    "robotomono": "RobotoMono[wght].ttf",
    "oswald": "Oswald[wght].ttf",
    "notosans": "NotoSans[wdth,wght].ttf",
    "nunitosans": "NunitoSans[YTLC,opsz,wdth,wght].ttf",
    "playfairdisplay": "PlayfairDisplay[wght].ttf",
    "nunito": "Nunito[wght].ttf",
    "raleway": "Raleway[wght].ttf",
    "manrope": "Manrope[wght].ttf",
    "robotoslab": "RobotoSlab[wght].ttf",
    "rubik": "Rubik[wght].ttf",
    "lora": "Lora[wght].ttf",
    "merriweather": "Merriweather[opsz,wdth,wght].ttf",
    "jetbrainsmono": "JetBrainsMono[wght].ttf",
    "jost": "Jost[wght].ttf",
    "ibmplexsans": "IBMPlexSans[wdth,wght].ttf",
    "sourcesans3": "SourceSans3[wght].ttf",
    "mulish": "Mulish[wght].ttf",
    "ptsans": "PT_Sans-Web-Bold.ttf",
    "cormorantgaramond": "CormorantGaramond[wght].ttf",
    "ibmplexmono": "IBMPlexMono-Bold.ttf",
    "firasans": "FiraSans-Bold.ttf",
    "ptserif": "PT_Serif-Web-Bold.ttf",
    "caveat": "Caveat[wght].ttf",
}
REFERENCE_ITALIC = "DejaVuSerif-Italic.ttf"
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class SubtitleStyle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    preset: str = "michelin"
    color: Color = "#FFFFFF"
    accent: Color = "#E5FF51"
    finish: Literal["outline", "shadow", "depth"] = "outline"

    font_size: int = Field(default=69, ge=28, le=112)
    weight: int = Field(default=700, ge=300, le=900)
    italic: bool = False
    underline: bool = False
    letter_case: Literal["upper", "original", "lower"] = "upper"
    tracking: int = Field(default=0, ge=-3, le=12)
    line_gap: int = Field(default=12, ge=0, le=48)
    alignment: Literal["left", "center", "right"] = "center"
    placement: Literal["scene", "top", "middle", "bottom"] = "scene"
    fill_opacity: int = Field(default=100, ge=0, le=100)
    stroke_color: Color | Literal["auto"] = "auto"
    stroke_width: Literal["auto"] | Annotated[int, Field(ge=0, le=12)] = "auto"
    stroke_position: Literal["outer", "center", "inner"] = "outer"
    stroke_opacity: int = Field(default=100, ge=0, le=100)
    shadow: Literal["auto", "on", "off"] = "auto"
    shadow_color: Color = "#55545E"
    shadow_opacity: int = Field(default=100, ge=0, le=100)
    shadow_angle: int = Field(default=53, ge=-180, le=180)
    shadow_distance: int = Field(default=10, ge=0, le=40)
    shadow_blur: float = Field(default=2.5, ge=0, le=16)
    shadow_spread: int = Field(default=2, ge=0, le=10)
    depth_size: int = Field(default=8, ge=1, le=18)
    depth_color: Color | Literal["auto"] = "auto"
    background: bool = False
    background_color: Color = "#121217"
    background_opacity: int = Field(default=75, ge=0, le=100)
    background_padding: int = Field(default=14, ge=0, le=36)
    background_radius: int = Field(default=10, ge=0, le=36)

    @property
    def has_shadow(self):
        return self.shadow == "on" or (
            self.shadow == "auto" and self.finish == "shadow"
        )

    @property
    def stroke(self):
        if self.stroke_width == "auto":
            return 3 if self.finish == "outline" else 1
        return self.stroke_width

    @field_validator("preset")
    @classmethod
    def known_font(cls, value):
        if value not in FONT_FILES:
            raise ValueError("Unknown subtitle font")
        return value

    def font_names(self) -> tuple[str, ...]:
        body = FONT_FILES[self.preset]
        return (body, REFERENCE_ITALIC) if self.preset == "michelin" else (body,)
