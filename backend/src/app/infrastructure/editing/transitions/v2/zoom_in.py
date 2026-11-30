import numpy as np

from .material import coat, cover, glow, grid, push, ramp, spectrum


def draw_frame(previous, current, progress):
    """Pass through an expanding octagonal lens with individually lit bevels."""
    x, y = grid(current.size)
    h_over_w = current.height / current.width
    dx, dy = x - 0.5, (y - 0.48) * h_over_w
    angle = np.arctan2(dy, dx) + np.pi / 8 + 0.34 * progress
    sector = np.pi / 4
    face = np.floor(angle / sector)
    radius = np.hypot(dx, dy) * np.cos(angle % sector - sector / 2)
    far = np.hypot(0.52, 0.54 * h_over_w)
    aperture = (far + 0.32) * progress**1.55 - 0.18 * (1 - progress)
    d = radius - aperture
    outside = push(previous, 1 + 0.84 * progress)
    inside = push(current, 1 + 0.55 * (1 - progress))
    image = cover(outside, inside, ramp(0.5 - d * current.width))
    image = cover(image, (21, 17, 39), 0.65 * glow(d - 0.048, 0.081))
    # The thick milled rim has a warm inner lip and a thin outer catch light.
    u = (d + 0.052) / 0.105
    band = ramp(u * 60) * ramp((1 - u) * 60)
    metal = spectrum(
        face / 8 + 0.30 * u + 0.22 * progress,
        [
            (242, 192, 124),
            (255, 242, 210),
            (82, 102, 124),
            (35, 39, 55),
            (165, 132, 103),
            (244, 217, 165),
        ],
    )
    ridges = (
        90 * glow(u - 0.08, 0.045)
        + 95 * glow(u - 0.89, 0.035)
        - 72 * glow(u - 0.68, 0.09)
    )
    image = coat(image, metal + ridges[..., None], band * 0.96)
    return cover(image, (255, 224, 180), glow(d + 0.078, 0.0035) * 0.85)
