from .optics import punch


def draw_frame(previous, current, progress):
    """Accelerate into the subject and match cut at the peak of the push."""
    return punch(previous, current, progress)
