from .optics import punch


def draw_frame(previous, current, progress):
    """Reverse the optical move to pull from a detail into the incoming wide shot."""
    return punch(current, previous, 1 - progress)
