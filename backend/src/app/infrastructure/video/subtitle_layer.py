"""Lay out all spoken words once and rasterize visible glyphs at 3× resolution."""

from functools import lru_cache
from math import ceil
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

from app.infrastructure.editing.subtitle_fonts import font_path

SCALE = 3
SAFE_WIDTH = 952 * SCALE


@lru_cache(maxsize=96)
def face(path: Path, size: int):
    font = ImageFont.truetype(str(path), size * SCALE)
    try:
        axes = font.get_variation_axes()
    except OSError:  # Static TrueType face.
        return font
    font.set_variation_by_axes(
        [
            max(a["minimum"], min(700, a["maximum"]))
            if a["name"] == b"Weight"
            else a["default"]
            for a in axes
        ]
    )
    return font


def outline(color):
    r, g, b = ImageColor.getrgb(color)
    return "#19191D" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 110 else "#F5F4EE"


def subtitle_masks(parts, style, paths=None, accent_rise=0):
    """Return pairs of body/accent masks for relief, outline and glyph fill."""
    names = style.font_names()
    paths = paths or {name: font_path(name) for name in names}
    for size in range(69, 0, -2):
        body, accent = face(paths[names[0]], size), face(paths[names[-1]], size)
        rows = [[]]
        widths = [0]
        gap = round(size * SCALE * 0.26)
        for word, emphasized, visible in parts:
            font = accent if emphasized else body
            left, top, right, bottom = font.getbbox(word, anchor="ls")
            width = max(ceil(font.getlength(word)), right) - min(left, 0)
            if rows[-1] and widths[-1] + gap + width > SAFE_WIDTH:
                rows.append([])
                widths.append(0)
            widths[-1] += width + (gap if rows[-1] else 0)
            rows[-1].append(
                (word, emphasized, visible, font, min(0, left), top, bottom, width)
            )
        if max(widths) <= SAFE_WIDTH and len(rows) <= 2:
            break

    pad = 10 * SCALE
    line_top = min(item[5] for row in rows for item in row)
    line_bottom = max(item[6] for row in rows for item in row)
    line_height = line_bottom - line_top + 12 * SCALE
    height = ceil((2 * pad + line_height * len(rows)) / SCALE)
    masks = [Image.new("L", (1080 * SCALE, height * SCALE)) for _ in range(6)]
    draws = [ImageDraw.Draw(mask) for mask in masks]
    for row, (items, width) in enumerate(zip(rows, widths, strict=True)):
        x = (1080 * SCALE - width) // 2
        for word, emphasized, visible, font, left, _, _, advance in items:
            if visible:
                part = int(emphasized)
                y = (
                    pad
                    - line_top
                    + row * line_height
                    + (accent_rise * SCALE if emphasized else 0)
                )
                point = (x - left, y)
                if style.finish == "shadow":
                    draws[part].text(
                        (point[0] + 6 * SCALE, y + 8 * SCALE),
                        word,
                        font=font,
                        anchor="ls",
                        fill=255,
                        stroke_width=2 * SCALE,
                    )
                elif style.finish == "depth":
                    for offset in range(1, 9):
                        draws[part].text(
                            (point[0] + offset * SCALE, y + offset * SCALE),
                            word,
                            font=font,
                            anchor="ls",
                            fill=255,
                            stroke_width=SCALE,
                        )
                draws[2 + part].text(
                    point,
                    word,
                    font=font,
                    anchor="ls",
                    fill=255,
                    stroke_width=(3 if style.finish == "outline" else 1) * SCALE,
                )
                draws[4 + part].text(point, word, font=font, anchor="ls", fill=255)
            x += advance + gap
    masks = [m.resize((1080, height), Image.Resampling.LANCZOS) for m in masks]
    if style.finish == "shadow":
        masks[:2] = [m.filter(ImageFilter.GaussianBlur(2.5)) for m in masks[:2]]
    return masks


def relief_color(color, finish):
    if finish == "shadow":
        return "#55545E"
    return tuple(
        round(channel * 0.55 + 30 * 0.45) for channel in ImageColor.getrgb(color)
    )


def styled_layer(parts, style, paths=None, accent_rise=0):
    masks = subtitle_masks(parts, style, paths, accent_rise)
    colors = [relief_color(c, style.finish) for c in (style.color, style.accent)]
    colors += [outline(style.color), outline(style.accent), style.color, style.accent]
    layer = Image.new("RGBA", masks[0].size)
    for mask, color in zip(masks, colors, strict=True):
        paint = Image.new("RGBA", mask.size, color)
        paint.putalpha(mask)
        layer = Image.alpha_composite(layer, paint)
    return layer
