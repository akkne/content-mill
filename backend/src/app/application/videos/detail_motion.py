"""Image-space directions for the opt-in Focus montage style."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Unit = Annotated[float, Field(ge=0, le=1)]
Point = tuple[Unit, Unit]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Technique = Literal["zoom", "highlight", "trace", "compare", "parallax", "still"]


class Geometry(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Box(Geometry):
    """Edges in the EXIF-oriented original, from top left to bottom right."""

    left: Unit = 0
    top: Unit = 0
    right: Unit = 1
    bottom: Unit = 1

    @model_validator(mode="after")
    def nonempty(self):
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("A source region must have positive width and height")
        return self

    def edges(self):
        return self.left, self.top, self.right, self.bottom


class DetailStyle(Geometry):
    layout: Literal["inset", "portrait"] = "inset"
    accent: Color = "#F97449"
    background: Color = "#191C20"
    amplitude: float = Field(default=0.025, gt=0, le=0.1)
    caption_face: Literal["project", "sans", "serif_italic"] = "sans"
    line_width: int = Field(default=6, ge=2, le=32)
    easing: Literal["smooth", "linear", "ease_out"] = "smooth"


class Still(Geometry):
    kind: Literal["still"]
    crop: Box = Field(default_factory=Box)


class Zoom(Geometry):
    kind: Literal["zoom"]
    pace: Literal["fast", "slow"] | None = None
    start_crop: Box = Field(default_factory=Box)
    end_crop: Box
    region: Box

    @model_validator(mode="after")
    def visible(self):
        c, r = self.end_crop, self.region
        if not (
            c.left <= r.left < r.right <= c.right
            and c.top <= r.top < r.bottom <= c.bottom
        ):
            raise ValueError(
                "The complete detail must be visible at the end of the zoom"
            )
        return self


class RegionView(Geometry):
    crop: Box = Field(default_factory=Box)
    region: Box

    @model_validator(mode="after")
    def region_in_view(self):
        c, r = self.crop, self.region
        if not (
            c.left <= r.left
            and c.top <= r.top
            and r.right <= c.right
            and r.bottom <= c.bottom
        ):
            raise ValueError("The chosen detail falls outside the visible crop")
        return self


class Highlight(RegionView):
    kind: Literal["highlight"]
    mode: Literal["marker", "outline", "dim"]


class Trace(Geometry):
    ink: Color | None = None
    kind: Literal["trace"]
    crop: Box = Field(default_factory=Box)
    points: list[Point] = Field(min_length=2, max_length=200)
    reverse: bool = False
    line: Literal["solid", "dotted"] = "solid"
    illustrative: bool = False


class Compare(RegionView):
    kind: Literal["compare"]
    second_asset: str = Field(min_length=1, max_length=160)
    anchor: Point
    second_anchor: Point
    second_scale: float = Field(default=1, ge=0.25, le=4)
    transition: Literal["cut", "wipe"]


class Parallax(Geometry):
    kind: Literal["parallax"]
    foreground: str = Field(min_length=1, max_length=160)
    background: str = Field(min_length=1, max_length=160)
    direction: Literal["left", "right", "up", "down"]
    margin: float = Field(gt=0, le=0.2)


Motion = Annotated[
    Still | Zoom | Highlight | Trace | Compare | Parallax, Field(discriminator="kind")
]


def companions(motion):
    if isinstance(motion, Compare):
        return (motion.second_asset,)
    if isinstance(motion, Parallax):
        return (motion.foreground, motion.background)
    return ()
