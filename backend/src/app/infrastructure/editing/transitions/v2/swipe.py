import numpy as np
from PIL import Image, ImageChops

from .material import coat, cover, glow, grid, ramp, spectrum


def draw_frame(previous, current, progress):
    """Two panes travel together, with a skewed prism riding their meeting edge."""
    x, y = grid(current.size)
    w, h = current.size
    lift = np.sin(np.pi * progress)
    tilt = 0.20 * lift
    edge = progress + tilt * (0.5 - y)
    d = x - edge
    offset = (progress + tilt * 0.5) * w
    shear = tilt * w / h

    def slide(image, shift):
        return image.transform(
            image.size,
            Image.Transform.AFFINE,
            (1, shear, shift - offset, 0, 1, 0),
            Image.Resampling.BICUBIC,
        )

    image = cover(slide(previous, 0), slide(current, w), ramp(0.5 - d * w))
    shadow = glow(d - 0.038 * lift, 0.062) * lift
    image = cover(
        image,
        ImageChops.multiply(image, Image.new("RGB", image.size, "#35334b")),
        shadow * 0.8,
    )
    # Parallel facets catch different parts of the same travelling reflection.
    u = -d / max(0.0001, 0.22 * lift)
    inside = ramp(u * 90) * ramp((1 - u) * 90)
    facet = np.where(u < 0.18, u * 3, np.where(u < 0.70, 0.73 - u, u + 0.15))
    phase = facet + y * 0.65 - progress * 0.65
    glass = spectrum(
        phase,
        [
            (40, 49, 95),
            (102, 193, 219),
            (224, 244, 255),
            (136, 102, 207),
            (244, 160, 180),
            (57, 62, 110),
        ],
    )
    glint = glow(u - 0.18, 0.015) + glow(u - 0.70, 0.008) + glow(u - 0.015, 0.015)
    return coat(
        image,
        glass + 112 * glint[..., None],
        inside * lift * (0.64 + 0.28 * glint).clip(0, 1),
    )
