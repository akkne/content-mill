import numpy as np
from PIL import Image

from .material import coat, cover, glow, grid, push, ramp, spectrum


def draw_frame(previous, current, progress):
    """Pull back from a print as three offset leaves bank out of the shot."""
    x, y = grid(current.size)
    w, h = current.size
    aspect = h / w
    image = push(current, 1 + 0.58 * (1 - progress))
    lift = np.sin(np.pi * progress)
    for depth in (2, 1, 0):
        scale = 1 - 0.69 * progress - 0.032 * depth * lift
        cx = 0.5 - 1.13 * progress**2.35 + depth * 0.112 * lift
        cy = 0.5 + 0.38 * progress**2 - depth * 0.072 * lift
        angle = -0.52 * progress + depth * 0.105 * lift
        c, s = np.cos(angle) / scale, np.sin(angle) / scale
        u = c * (x - cx) + s * (y - cy) * aspect
        v = -s * (x - cx) / aspect + c * (y - cy)
        # Signed distance in print-width units, including rounded paper corners.
        corner = 0.035 * lift
        qx = np.abs(u) - 0.5 + corner
        qy = (np.abs(v) - 0.5) * aspect + corner
        d = (
            np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
            + np.minimum(np.maximum(qx, qy), 0)
            - corner
        )
        image = cover(image, (20, 14, 32), glow(d - 0.026, 0.067) * 0.72 * lift)
        if depth:
            paper = spectrum(
                0.32 * u + 0.72 * v + depth * 0.33 + progress * 0.5,
                [
                    (32, 43, 65),
                    (112, 199, 201),
                    (242, 206, 171),
                    (178, 120, 156),
                    (60, 64, 97),
                ],
            )
            image = coat(image, paper, ramp(0.5 - d * w * scale))
        else:
            matrix = (
                c,
                s,
                w * (0.5 - c * cx - s * cy * aspect),
                -s,
                c,
                h * (0.5 + s * cx / aspect - c * cy),
            )
            print_face = previous.transform(
                previous.size, Image.Transform.AFFINE, matrix, Image.Resampling.BICUBIC
            )
            image = cover(image, print_face, ramp(0.5 - d * w * scale))
            border = ramp((d + 0.024 * lift) * w * scale) * ramp(0.5 - d * w * scale)
            image = cover(image, (255, 234, 207), border * lift)
    return image
