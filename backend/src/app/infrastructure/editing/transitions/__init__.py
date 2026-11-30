"""Published Pillow transitions, version 1. Inputs are composited RGB video frames."""

from app.infrastructure.editing.transitions import (
    dissolve,
    swipe,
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
    if frame == 0:
        return previous.copy()
    if frame >= transition.frames - 1:
        return current
    t = frame / (transition.frames - 1)
    return EFFECTS[transition.kind](previous, current, t * t * (3 - 2 * t))
