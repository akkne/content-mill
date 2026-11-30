"""Draw the transparent caption layer at the first spoken frame of “бесплатно”."""

import sys
from pathlib import Path

from PIL import Image

from app.application.videos.reference_plan import FPS, ReferencePlan
from app.infrastructure.video.reference_render import SIZE, caption_image


def draw_frame(plan, group, frame):
    ms = frame * 1000 / FPS
    canvas = Image.new("RGBA", SIZE)
    if not plan.words[group.first].start_ms <= ms < plan.words[group.last].end_ms:
        return canvas
    active = max(
        i for i in range(group.first, group.last + 1) if plan.words[i].start_ms <= ms
    )
    age = int((ms - plan.words[active].start_ms) * FPS / 1000)
    rise = (8, 3, 1)[age] if active == group.accent_word and 0 <= age < 3 else 0
    layer = caption_image(
        plan, group, active, portrait=False, light=False, accent_rise=rise
    )
    canvas.alpha_composite(layer, (0, 1320))
    return canvas


if __name__ == "__main__":
    folder = Path(sys.argv[1])  # Unpacked focus-michelin.zip
    plan = ReferencePlan.model_validate_json((folder / "edit-plan.json").read_text())
    group = next(group for group in plan.captions if group.accent_word == 6)
    first_accent_frame = (plan.words[6].start_ms * FPS + 999) // 1000
    draw_frame(plan, group, first_accent_frame).save("midpoint.png")
