"""Place a photo or video frame on a 1080×1920 canvas, as in the In Focus edit."""

from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageOps

WINDOW_SIZE = (948, 754)
WINDOW_BOX = (66, 413, 1014, 1167)
WINDOW_BLACK = "#070808"


@lru_cache(maxsize=32)
def window_mask(size):
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size[0] - 1, size[1] - 1), radius=30, fill=255
    )
    return mask


def place_in_window(canvas, picture, framing="whole"):
    canvas.paste(WINDOW_BLACK, (0, 0, *canvas.size))
    fit = ImageOps.fit if framing == "detail" else ImageOps.contain
    picture = fit(picture, WINDOW_SIZE, Image.Resampling.LANCZOS)
    mask = window_mask(picture.size)
    if "A" in picture.getbands():
        mask = ImageChops.multiply(mask, picture.getchannel("A"))
    canvas.paste(picture, (540 - picture.width // 2, 790 - picture.height // 2), mask)
