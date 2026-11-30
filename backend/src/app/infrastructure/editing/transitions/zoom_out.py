from PIL import Image


def draw_frame(previous, current, progress):
    """Reveal the incoming shot close up, then settle into its full framing."""
    dx = current.width * 0.17 * (1 - progress)
    dy = current.height * 0.17 * (1 - progress)
    enlarged = current.resize(
        current.size,
        Image.Resampling.BICUBIC,
        box=(dx, dy, current.width - dx, current.height - dy),
    )
    return Image.blend(previous, enlarged, 1 - (1 - progress) ** 2)
