"""Lay out a whole caption, then reveal its styled words on the recording clock."""

from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from math import ceil, cos, radians, sin
from pathlib import Path
from unicodedata import combining, normalize

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont

from app.infrastructure.editing.subtitle_fonts import font_data

SCALE = 3
WIDTH = 1080


@lru_cache(maxsize=96)
def face(path: Path | bytes, size: int, weight: int):
    font = ImageFont.truetype(
        BytesIO(path) if isinstance(path, bytes) else str(path), size * SCALE
    )
    try:
        axes = font.get_variation_axes()
    except OSError:
        # Fixed faces keep their packaged weight at 700. Other weights adjust
        # their outline in the supersampled glyph mask.
        return font, round((weight - 700) * size * SCALE / 18000)
    font.set_variation_by_axes(
        [
            max(a["minimum"], min(weight, a["maximum"]))
            if a["name"] == b"Weight"
            else a["default"]
            for a in axes
        ]
    )
    return font, 0


def outline(color):
    r, g, b = ImageColor.getrgb(color)
    return "#19191D" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 110 else "#F5F4EE"


@dataclass
class WordShape:
    runs: list
    font: ImageFont.FreeTypeFont
    fixed_weight: int
    left: int
    top: int
    right: int
    bottom: int
    advance: int
    slant: int

    def stamp(self, stroke, underline):
        pad = (stroke + 2) * SCALE + abs(self.fixed_weight)
        mask = Image.new(
            "L",
            (
                self.right - self.left + 2 * pad + self.slant,
                self.bottom - self.top + 2 * pad,
            ),
        )
        x, y = pad - self.left, pad - self.top
        draw = ImageDraw.Draw(mask)
        for offset, text in self.runs:
            draw.text(
                (x + offset, y),
                text,
                font=self.font,
                anchor="ls",
                fill=255,
                stroke_width=stroke * SCALE + max(0, self.fixed_weight),
            )
        if underline:
            draw.rectangle(
                (
                    pad,
                    y + SCALE,
                    pad + self.right - self.left,
                    y + max(2 * SCALE, self.font.size // 14),
                ),
                fill=255,
            )
        if self.fixed_weight < 0:
            mask = mask.filter(ImageFilter.MinFilter(1 + 2 * abs(self.fixed_weight)))
        if self.slant:
            shear = self.slant / max(1, self.bottom - self.top)
            mask = mask.transform(
                mask.size,
                Image.Transform.AFFINE,
                (1, shear, -shear * (mask.height - pad), 0, 1, 0),
                Image.Resampling.BICUBIC,
            )
        return mask, (-pad, self.top - pad)


def shape_word(text, face_info, style):
    font, fixed_weight = face_info
    runs = [(0, text)]
    if style.tracking:
        clusters = []
        for char in normalize("NFC", text):
            if combining(char) and clusters:
                clusters[-1] += char
            else:
                clusters.append(char)
        runs = []
        offset = 0.0
        for i, cluster in enumerate(clusters):
            runs.append((round(offset), cluster))
            if i + 1 < len(clusters):
                following = clusters[i + 1]
                offset += (
                    font.getlength(cluster + following)
                    - font.getlength(following)
                    + style.tracking * SCALE
                )
    boxes = [(offset, font.getbbox(chunk, anchor="ls")) for offset, chunk in runs]
    left = min([0, *(offset + b[0] for offset, b in boxes)])
    top = min(b[1] for _, b in boxes)
    right = max(offset + b[2] for offset, b in boxes)
    bottom = max(b[3] for _, b in boxes)
    if style.underline:
        bottom = max(bottom, font.size // 14 + SCALE)
    slant = ceil((bottom - top) * 0.20) if style.italic else 0
    advance = max(right, ceil(runs[-1][0] + font.getlength(runs[-1][1]))) - left + slant
    return WordShape(runs, font, fixed_weight, left, top, right, bottom, advance, slant)


def layout(parts, style, paths, safe_width):
    names = style.font_names()
    for size in range(style.font_size, 0, -1):
        faces = [
            face(paths[name], size, style.weight) for name in (names[0], names[-1])
        ]
        gap = max(1, round(size * SCALE * 0.26) + style.tracking * SCALE)
        rows, widths = [[]], [0]
        for word, accent, visible in parts:
            shape = shape_word(word, faces[int(accent)], style)
            if rows[-1] and widths[-1] + gap + shape.advance > safe_width:
                rows.append([])
                widths.append(0)
            widths[-1] += shape.advance + (gap if rows[-1] else 0)
            rows[-1].append((shape, int(accent), visible))
        if len(rows) <= 2 and max(widths) <= safe_width:
            break
    return rows, widths, gap


def paint_word(draws, shape, part, x, baseline, style, dx, dy):
    stamps = {}

    def paint(index, stroke, ox=0, oy=0):
        if stroke not in stamps:
            stamps[stroke] = shape.stamp(stroke, style.underline)
        mask, (sx, sy) = stamps[stroke]
        draws[index + part].bitmap(
            (x + sx + ox * SCALE, baseline + sy + oy * SCALE), mask, fill=255
        )

    if style.has_shadow:
        paint(1, style.shadow_spread, dx, dy)
    if style.finish == "depth":
        for offset in range(1, style.depth_size + 1):
            paint(3, 1, offset, offset)
    if style.stroke:
        outside = {"outer": style.stroke, "center": style.stroke // 2, "inner": 0}[
            style.stroke_position
        ]
        paint(5, outside)
    paint(7, 0)


def stroke_ring(expanded, glyph, inset):
    if not inset:
        return ImageChops.subtract(expanded, glyph)
    bounds = glyph.getbbox()
    if not bounds:
        return expanded
    x, y, r, b = bounds
    core = glyph.crop((x - 1, y - 1, r + 1, b + 1))
    for _ in range(inset):
        core = core.filter(ImageFilter.MinFilter(3))
    interior = Image.new("L", glyph.size)
    interior.paste(core, (x - 1, y - 1))
    return ImageChops.subtract(expanded, interior)


def subtitle_masks(parts, style, paths=None, accent_rise=0):
    """Background, then body/accent pairs for shadow, depth, stroke and fill."""
    paths = paths or {name: font_data(name) for name in style.font_names()}
    dx = round(cos(radians(style.shadow_angle)) * style.shadow_distance)
    dy = round(sin(radians(style.shadow_angle)) * style.shadow_distance)
    reach = style.shadow_spread + ceil(3 * style.shadow_blur) if style.has_shadow else 0
    shadow_pad = reach + max(abs(dx), abs(dy)) if style.has_shadow else 0
    bg_pad = style.background_padding if style.background else 0
    side = max(64, shadow_pad + 5, bg_pad + 5)
    parts = [
        (
            w.upper()
            if style.letter_case == "upper"
            else w.lower()
            if style.letter_case == "lower"
            else w,
            a,
            v,
        )
        for w, a, v in parts
    ]
    rows, widths, gap = layout(parts, style, paths, (WIDTH - 2 * side) * SCALE)
    shapes = [s for row in rows for s, _, _ in row]
    line_top, line_bottom = min(s.top for s in shapes), max(s.bottom for s in shapes)
    line_height = line_bottom - line_top + style.line_gap * SCALE
    pad = (
        max(
            10,
            bg_pad + 2,
            style.stroke + 2,
            shadow_pad,
            style.depth_size + 2 if style.finish == "depth" else 0,
        )
        * SCALE
    )
    height = ceil(
        (2 * pad + line_height * len(rows) + max(0, accent_rise) * SCALE) / SCALE
    )
    masks = [Image.new("L", (WIDTH * SCALE, height * SCALE)) for _ in range(9)]
    draws = [ImageDraw.Draw(mask) for mask in masks]
    for row, (items, width) in enumerate(zip(rows, widths, strict=True)):
        start = {
            "left": side * SCALE,
            "center": (WIDTH * SCALE - width) // 2,
            "right": (WIDTH - side) * SCALE - width,
        }[style.alignment]
        x = start
        y = pad - line_top + row * line_height
        if style.background:
            bounds = (
                x - bg_pad * SCALE,
                y + line_top - bg_pad * SCALE,
                x + width + bg_pad * SCALE,
                y + line_bottom + bg_pad * SCALE,
            )
            draws[0].rounded_rectangle(
                bounds, radius=style.background_radius * SCALE, fill=255
            )
        for shape, part, visible in items:
            if visible:
                baseline = y + (accent_rise * SCALE if part else 0)
                paint_word(draws, shape, part, x, baseline, style, dx, dy)
            x += shape.advance + gap
    masks = [m.resize((WIDTH, height), Image.Resampling.LANCZOS) for m in masks]
    if style.has_shadow and style.shadow_blur:
        masks[1:3] = [
            m.filter(ImageFilter.GaussianBlur(style.shadow_blur)) for m in masks[1:3]
        ]
    # Separate the ring so its ink and opacity are independent of the fill.
    for i in range(2):
        inset = {"outer": 0, "inner": style.stroke, "center": ceil(style.stroke / 2)}[
            style.stroke_position
        ]
        masks[5 + i] = stroke_ring(masks[5 + i], masks[7 + i], inset)
    return masks


def relief_color(color):
    return tuple(
        round(channel * 0.55 + 30 * 0.45) for channel in ImageColor.getrgb(color)
    )


def styled_layer(parts, style, paths=None, accent_rise=0):
    masks = subtitle_masks(parts, style, paths, accent_rise)
    inks = (style.color, style.accent)
    paints = [(style.background_color, style.background_opacity)] + [
        (style.shadow_color, style.shadow_opacity)
    ] * 2
    paints += [
        (relief_color(c) if style.depth_color == "auto" else style.depth_color, 100)
        for c in inks
    ]
    paints += [
        (
            outline(c) if style.stroke_color == "auto" else style.stroke_color,
            style.stroke_opacity,
        )
        for c in inks
    ]
    paints += [(c, style.fill_opacity) for c in inks]
    layer = Image.new("RGBA", masks[0].size)
    for index in (0, 1, 2, 3, 4, 7, 8, 5, 6):
        mask = masks[index]
        color, opacity = paints[index]
        if opacity and mask.getbbox():
            paint = Image.new("RGBA", mask.size, color)
            paint.putalpha(
                mask
                if opacity == 100
                else mask.point(lambda v, alpha=opacity: round(v * alpha / 100))
            )
            layer = Image.alpha_composite(layer, paint)
    return layer


def caption_y(style, height, scene_y):
    if not style or style.placement == "scene":
        return min(scene_y, 1920 - height)
    return {"top": 96, "middle": (1920 - height) // 2, "bottom": 1824 - height}[
        style.placement
    ]
