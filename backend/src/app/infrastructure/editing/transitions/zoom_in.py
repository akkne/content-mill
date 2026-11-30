from PIL import Image


def draw_frame(previous, current, progress):
    """Move into the outgoing shot and resolve onto the next one."""
    dx = previous.width * 0.17 * progress
    dy = previous.height * 0.17 * progress
    enlarged = previous.resize(
        previous.size,
        Image.Resampling.BICUBIC,
        box=(dx, dy, previous.width - dx, previous.height - dy),
    )
    return Image.blend(enlarged, current, progress**2)
