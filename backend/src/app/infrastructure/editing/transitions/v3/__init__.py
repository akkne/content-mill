from . import dissolve, swipe, wipe, zoom_in, zoom_out

EFFECTS = {
    "swipe": swipe.draw_frame,
    "zoom_in": zoom_in.draw_frame,
    "zoom_out": zoom_out.draw_frame,
    "wipe": wipe.draw_frame,
    "dissolve": dissolve.draw_frame,
}
