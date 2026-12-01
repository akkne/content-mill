"""Small drawing primitives copied into editable animation.py files."""

import math

from app.infrastructure.video.reference_graphics import font


def phase(t, start=0, end=1):
    return min(1.0, max(0.0, (t - start) / (end - start)))


def smooth(t):
    return t * t * (3 - 2 * t)


def out(t):
    return 1 - (1 - t) ** 3


def polar(x, y, radius, degrees):
    angle = math.radians(degrees)
    return (x + radius * math.cos(angle), y + radius * math.sin(angle))


def disc(draw, x, y, r, fill, outline=None, width=1):
    draw.ellipse((x - r, y - r, x + r, y + r), fill=fill, outline=outline, width=width)


def fitted(value, size, width, italic=False):
    face = font(round(size), italic)
    measured = face.getlength(str(value))
    if measured > width:
        face = font(max(1, int(size * width / measured)), italic)
    return face


def text_at(draw, xy, value, size, fill, width=860, anchor="mm", italic=False):
    draw.text(
        xy,
        str(value),
        font=fitted(value, size, width, italic),
        fill=fill,
        anchor=anchor,
    )
