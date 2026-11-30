from PIL import Image, ImageFilter


def draw_frame(previous, current, progress):
    """Cut at peak shutter blur. The camera travels right on both sides of the cut."""
    outgoing = progress < 0.5
    speed = (2 * progress if outgoing else 2 * (1 - progress)) ** 1.35
    shot = previous if outgoing else current
    w, h = shot.size
    # Overscan supplies real pixels at the edge as the camera pans.
    margin = 0.19 * speed
    left = w * margin if outgoing else 0
    top = h * margin / 2
    shot = shot.resize(
        shot.size,
        Image.Resampling.BICUBIC,
        box=(left, top, left + w * (1 - margin), h - top),
    )
    # A continuous horizontal shutter streak, with no repeated ghost silhouettes.
    return shot.filter(ImageFilter.BoxBlur((0.20 * w * speed, 0)))
