from PIL import Image


def draw_frame(previous, current, progress):
    """A short registered mix, using only the two shots' own colours."""
    return Image.blend(previous, current, progress)
