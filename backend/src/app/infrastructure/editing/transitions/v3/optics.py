from math import exp

from PIL import Image


def shutter(sample, center, span):
    """Five exposures from the same shot, integrated over a short shutter interval."""
    image = sample(center - span / 2)
    for index in range(1, 5):
        exposure = sample(center + span * (index / 4 - 0.5))
        image = Image.blend(image, exposure, 1 / (index + 1))
    return image


def punch(outgoing, incoming, t):
    # Each half uses a single exposure source. Cut at peak camera speed.
    if t < 0.5:
        speed = 2 * t
        source = outgoing
        magnification = 1 + 0.30 * speed**2
    else:
        speed = exp(-9 * (t - 0.5))
        source = incoming
        magnification = 1 + 0.055 * speed
    w, h = source.size

    def sample(scale):
        dx = w * (1 - 1 / max(1, scale)) / 2
        dy = h * (1 - 1 / max(1, scale)) / 2
        return source.resize(
            source.size, Image.Resampling.BICUBIC, box=(dx, dy, w - dx, h - dy)
        )

    return shutter(sample, magnification, 0.095 * speed**2)
