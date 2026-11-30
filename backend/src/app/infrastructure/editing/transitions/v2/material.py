"""Sample lighting on a compact grid and composite it over full-resolution footage."""

from functools import lru_cache

import numpy as np
from PIL import Image


@lru_cache(maxsize=8)
def grid(size):
    w, h = size
    scale = min(1, 800 / max(w, h))
    nx, ny = max(1, round(w * scale)), max(1, round(h * scale))
    x = (np.arange(nx, dtype=np.float32) + 0.5) / nx
    y = (np.arange(ny, dtype=np.float32)[:, None] + 0.5) / ny
    return x, y


def ramp(value):
    value = np.clip(value, 0, 1)
    return value * value * (3 - 2 * value)


def glow(distance, width):
    return np.exp(-np.square(distance / width))


def layer(pixels, size):
    image = Image.fromarray(np.uint8(np.clip(pixels, 0, 255)))
    return (
        image if image.size == size else image.resize(size, Image.Resampling.BILINEAR)
    )


def cover(base, surface, opacity):
    return Image.composite(surface, base, layer(255 * opacity, base.size))


def coat(base, rgb, opacity):
    return cover(base, layer(rgb, base.size), opacity)


def spectrum(phase, colors):
    """Interpolate a repeating row of material swatches."""
    table = np.asarray([*colors, colors[0]], dtype=np.float32)
    index = (phase % 1) * len(colors)
    lower = np.minimum(index.astype(int), len(colors) - 1)
    return table[lower] + (table[lower + 1] - table[lower]) * (index - lower)[..., None]


def push(image, scale, center=(0.5, 0.5)):
    w, h = image.size
    margin = 1 - 1 / scale
    left, top = w * center[0] * margin, h * center[1] * margin
    return image.resize(
        image.size,
        Image.Resampling.BICUBIC,
        box=(left, top, left + w / scale, top + h / scale),
    )
