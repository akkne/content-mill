"""Lay out all spoken words once and rasterize visible glyphs at 3× resolution."""

from functools import lru_cache
from math import ceil
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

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


def styled_layer(parts, style, paths=None, accent_rise=0):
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
    line_height = line_bottom - line_top + 9 * SCALE
    height = ceil((2 * pad + line_height * len(rows)) / SCALE)
    layer = Image.new("RGBA", (1080 * SCALE, height * SCALE))
    draw = ImageDraw.Draw(layer)
    for row, (items, width) in enumerate(zip(rows, widths, strict=True)):
        x = (layer.width - width) // 2
        for word, emphasized, visible, font, left, _, _, advance in items:
            if visible:
                color = style.accent if emphasized else style.color
                edge = outline(color)
                baseline = (
                    pad
                    - line_top
                    + row * line_height
                    + (accent_rise * SCALE if emphasized else 0)
                )
                point = (x - left, baseline)
                if style.finish != "outline":
                    depth = 5 if style.finish == "depth" else 3
                    for offset in range(depth, 0, -1):
                        draw.text(
                            (point[0] + offset * SCALE, baseline + offset * SCALE),
                            word,
                            font=font,
                            anchor="ls",
                            fill=edge,
                            stroke_width=2 * SCALE,
                            stroke_fill=edge,
                        )
                        if style.finish == "shadow":
                            break
                draw.text(
                    point,
                    word,
                    font=font,
                    anchor="ls",
                    fill=color,
                    stroke_width=2 * SCALE,
                    stroke_fill=edge,
                )
            x += advance + gap
    return layer.resize((1080, height), Image.Resampling.LANCZOS)
