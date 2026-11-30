from PIL import Image


def draw_frame(previous, current, progress):
    """Keep both pictures registered as the next one gains opacity."""
    return Image.blend(previous, current, progress)
