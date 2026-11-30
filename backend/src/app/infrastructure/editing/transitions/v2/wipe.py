import numpy as np

from .material import coat, cover, glow, grid, ramp, spectrum


def draw_frame(previous, current, progress):
    """A folded length of satin sweeps upward, casting a shadow on the old shot."""
    x, y = grid(current.size)
    edge = 1.28 - 1.57 * progress + 0.105 * np.sin(5.3 * x - 3.7 * progress) - 0.08 * x
    d = y - edge
    image = cover(previous, current, ramp(d * current.height + 0.5))
    image = cover(image, (24, 10, 45), glow(d + 0.035, 0.057) * 0.78)
    width = 0.16 + 0.061 * np.cos(5 * x + 2 * progress)
    u = d / width
    ribbon = ramp(u * 110) * ramp((1 - u) * 110)
    fold = 0.54 + 0.22 * np.sin(5.3 * x - 3.7 * progress + 1)
    phase = 0.54 * x + 0.52 * progress + np.where(u < fold, 0.48 * u, -0.59 * u + 0.88)
    silk = spectrum(
        phase,
        [
            (54, 26, 95),
            (143, 67, 163),
            (248, 152, 156),
            (255, 215, 157),
            (99, 202, 202),
            (63, 75, 150),
        ],
    )
    lighting = 75 * glow(u - fold, 0.055) - 93 * glow(u - fold - 0.088, 0.09)
    lighting += 90 * glow(u - 0.016, 0.022) + 46 * glow(u - 0.97, 0.024)
    image = coat(image, silk + lighting[..., None], ribbon * 0.96)
    return cover(image, (253, 210, 180), glow(d - width - 0.014, 0.0025) * 0.85)
