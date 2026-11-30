"""Versioned transitions. Inputs are composited RGB video frames."""

from app.infrastructure.editing.transitions import (
    dissolve,
    swipe,
    v2,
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

MOTION_EFFECTS = {
    "swipe": v2.swipe.draw_frame,
    "zoom_in": v2.zoom_in.draw_frame,
    "zoom_out": v2.zoom_out.draw_frame,
    "wipe": v2.wipe.draw_frame,
    "dissolve": v2.dissolve.draw_frame,
}


def compose(previous, current, transition, frame):
    if frame == 0:
        return previous.copy()
    if frame >= transition.frames - 1:
        return current
    t = frame / (transition.frames - 1)
    effects = MOTION_EFFECTS if transition.version == 2 else EFFECTS
    return effects[transition.kind](previous, current, t * t * (3 - 2 * t))
