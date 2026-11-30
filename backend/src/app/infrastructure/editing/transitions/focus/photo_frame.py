"""Render a catalog photo effect with the same crop, mask and optics as the editor."""

import json
from pathlib import Path

from PIL import Image

from app.application.videos.detail_motion import DetailStyle
from app.application.videos.reference_plan import Card
from app.infrastructure.video.detail_motion import DetailPicture
from app.infrastructure.video.reference_render import SIZE, place_in_window


def prepare_frame(folder: Path, visual: dict):
    shot = Card.model_validate(visual)
    manifest = json.loads((folder / "assets.json").read_text())
    assets = {key: folder / path for key, path in manifest["images"].items()}
    plan = json.loads((folder / "edit-plan.json").read_text())
    style = DetailStyle.model_validate(plan["detail_style"])
    picture = DetailPicture(
        assets[shot.asset], shot.motion, assets, style, plan["language"]
    )

    def draw_frame(progress: float):
        frame = Image.new("RGB", SIZE, style.background)
        if shot.photo_window:
            place_in_window(frame, picture.render(progress))
        else:
            picture.draw(frame, progress)
        return frame

    return draw_frame
