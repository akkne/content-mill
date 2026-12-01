"""Versioned transitions. Inputs are composited RGB video frames."""

from PIL import Image, ImageDraw

from app.infrastructure.editing.transitions import (
    dissolve,
    swipe,
    v3,
    wipe,
    zoom_in,
    zoom_out,
)

EFFECTS = {
    "swipe": swipe.draw_frame,
    "zoom_in": zoom_in.draw_frame,
    "zoom_out": zoom_out.draw_frame,
    "wipe": wipe.draw_frame,
    "dissolve": dissolve.draw_frame,
}


def compose(previous, current, transition, frame):
    # Retired decorative presets resolve to a quick cut even in a saved v2 plan.
    frames = (
        transition.frames if transition.version == 1 else min(transition.frames, 10)
    )
    if frame == 0:
        return previous.copy()
    if frame >= frames - 1:
        return current
    t = frame / (frames - 1)
    if transition.kind == "custom":
        mask = Image.new("L", current.size)
        points = [
            (
                round((x0 + (x1 - x0) * t) * current.width),
                round((y0 + (y1 - y0) * t) * current.height),
            )
            for (x0, y0), (x1, y1) in zip(
                transition.mask.start, transition.mask.end, strict=True
            )
        ]
        ImageDraw.Draw(mask).polygon(points, fill=255)
        return Image.composite(current, previous, mask)
    effects = EFFECTS if transition.version == 1 else v3.EFFECTS
    return effects[transition.kind](previous, current, t * t * (3 - 2 * t))
