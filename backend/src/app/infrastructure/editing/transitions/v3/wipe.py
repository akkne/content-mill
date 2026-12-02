from functools import lru_cache
from io import BytesIO

import numpy as np
from PIL import Image, ImageFilter

from app.infrastructure.starter_prompts.templates import load_catalog


@lru_cache(maxsize=4)
def foreground(size):
    w, h = size
    with Image.open(BytesIO(load_catalog().read("references/lamppost.png"))) as source:
        width = max(1, round(h * source.width / source.height))
        # Blur premultiplied colour so the defocused contour has no dark fringe.
        rgb = source.convert("RGBa").resize((width, h), Image.Resampling.BICUBIC)
    rgb = rgb.filter(ImageFilter.GaussianBlur(max(0.6, w * 0.004)))
    plate = rgb.convert("RGBA")
    alpha = np.asarray(plate.getchannel("A"))
    solid = alpha >= alpha.max(axis=1, keepdims=True) / 2
    center = (solid.argmax(axis=1) + width - 1 - solid[:, ::-1].argmax(axis=1)) // 2
    return plate, center


def draw_frame(previous, current, progress):
    """Hide the seam inside a photographed near-lens lamppost crossing right to left."""
    w = current.width
    plate, center = foreground(current.size)
    left = round(w - (w + plate.width) * progress)
    # The join lies inside opaque metal on every row. Its trailing contour reveals B.
    reveal = np.arange(w) >= (left + center[:, None])
    frame = Image.composite(current, previous, Image.fromarray(reveal))
    frame.paste(plate, (left, 0), plate)
    return frame
