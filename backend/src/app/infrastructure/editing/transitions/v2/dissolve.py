import numpy as np

from .material import coat, cover, glow, grid, ramp, spectrum


def draw_frame(previous, current, progress):
    """A light leak develops the next exposure in wandering amber and rose contours."""
    x, y = grid(current.size)
    # Smooth, frame-coherent turbulence keeps the advancing emulsion front continuous.
    wave = y + 0.24 * np.sin(6.8 * x + 3.4 * y + progress)
    field = (
        0.64 * x
        + 0.40 * y
        + 0.21 * np.sin(6.2 * wave + 2.3 * x)
        + 0.065 * np.sin(16 * x - 9 * y)
        + 0.018 * np.sin(36 * wave)
    )
    d = (1.62 * progress - 0.30) - field
    gain = np.sin(np.pi * progress) ** 0.8
    image = cover(previous, current, ramp(0.5 + 3.8 * d))
    halo = glow(d, 0.16) * gain
    dye = spectrum(
        0.42 * y - 0.24 * x + 1.6 * d + progress * 0.25,
        [
            (243, 109, 50),
            (251, 168, 77),
            (240, 117, 122),
            (153, 92, 153),
            (230, 94, 70),
        ],
    )
    image = coat(image, dye, halo * 0.77)
    image = cover(image, (255, 199, 132), glow(d, 0.064) * gain * 0.84)
    return cover(image, (255, 244, 209), glow(d - 0.006, 0.024) * gain * 0.86)
