"""Version 1 motion curves and geometry adapted from docs/edit/motion_templates.py."""

import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

PAPER, INK, RED, GRID = "#F5F4EE", "#151718", "#DB3349", "#494B50"


def unit(x):
    return min(1.0, max(0.0, x))


def ease_out(x):
    return 1 - (1 - unit(x)) ** 3


@lru_cache(maxsize=128)
def font(size, italic=False):
    name = "DejaVuSerif-Italic.ttf" if italic else "DejaVuSans-Bold.ttf"
    return ImageFont.truetype(
        str(Path(__file__).with_name("reference_fonts") / name), size
    )


def label(draw, xy, value, size, color, italic=False, max_width=950):
    value = str(value)
    face = font(size, italic)
    while draw.textlength(value, font=face) > max_width and size > 12:
        size -= 2
        face = font(size, italic)
    draw.text(xy, value, font=face, anchor="mm", fill=color)


def share(im, draw, p, s):
    fraction = s["percent"] / 100
    if not 0 <= fraction <= 1:
        raise ValueError("percent должен быть от 0 до 100")
    if fraction in (0, 1):
        draw.ellipse((142, 297, 938, 1093), fill=s["accent"] if fraction else "#2D2E31")
        return
    arc = 360 * fraction
    center, radius = (540, 695), 398
    bounds = (142, 297, 938, 1093)
    draw.pieslice(
        bounds,
        -90 + arc,
        -90 + arc + max(0.01, (360 - arc) * ease_out(p / 0.22)),
        fill="#2D2E31",
    )
    show = unit((p - 0.18) / 0.12)
    if show:
        mid = math.radians(-90 + arc / 2)
        offset = 80 * ease_out((p - 0.30) / 0.20)
        dx, dy = offset * math.cos(mid), offset * math.sin(mid)
        x, y = center
        draw.pieslice(
            (x + dx - radius, y + dy - radius, x + dx + radius, y + dy + radius),
            -90,
            -90 + arc * show,
            fill=s["accent"],
        )


def calendar_page(header, number):
    page = Image.new("RGBA", (800, 840))
    d = ImageDraw.Draw(page)
    d.rounded_rectangle((0, 0, 799, 839), 48, fill=PAPER)
    d.rounded_rectangle((0, 0, 799, 198), 48, fill="#BD1930")
    d.rectangle((0, 145, 799, 198), fill="#BD1930")
    label(d, (400, 100), header, 62, "white", max_width=740)
    label(d, (400, 503), number, 380, INK, max_width=740)
    return page


def calendar(im, draw, p, s):
    first, last = s["first"], s["last"]
    if last < first:
        raise ValueError("Дни календаря должны идти вперёд")
    step = unit((p - 0.10) / 0.66) * (last - first)
    n = first + math.floor(step)
    base = calendar_page(s["header"], n)
    im.paste(base, (140, 316), base)
    frac = step % 1
    if n < last and frac > 0.02:
        nxt = calendar_page(s["header"], n + 1)
        im.paste(nxt, (140, 316), nxt)
        top = base.rotate(13 * frac, Image.Resampling.BICUBIC, expand=True)
        top.putalpha(top.getchannel("A").point(lambda a: round(a * (1 - frac))))
        im.paste(top, (140 - round(105 * frac), 316 - round(586 * frac**1.6)), top)


def money(im, draw, p, s):
    start, end = s["first"], s["last"]
    if min(start, end) <= 0:
        raise ValueError("Для логарифмического роста суммы должны быть положительными")
    t = unit((p - 0.04) / 0.74)
    number = round(
        math.exp(math.log(start) + (math.log(end) - math.log(start)) * t**1.85)
    )
    if t == 1:
        number = end
    text = s.get("prefix", "") + f"{number:,}".replace(",", " ")
    if 0.73 < p < 0.77:
        label(draw, (548, 731), text, 182, "#AC3546")
    label(draw, (540, 728), text, 182, s["accent"])


def points_at(values, progress):
    if len(values) < 2 or not all(0 <= v <= 1 for v in values):
        raise ValueError("Каждая траектория содержит не меньше двух точек от 0 до 1")
    stop = unit(progress) * (len(values) - 1)
    whole = int(stop)

    def xy(i, v):
        return (72 + 936 * i / (len(values) - 1), 1055 - 720 * v)

    pts = [xy(i, v) for i, v in enumerate(values[: whole + 1])]
    if whole + 1 < len(values):
        v = values[whole] + (values[whole + 1] - values[whole]) * (stop - whole)
        pts.append(xy(stop, v))
    return pts


def paths(im, draw, p, s):
    label(draw, (540, 244), f"{s['unit']} · {s['period']}", 58, PAPER)
    for i in range(5):
        x = 72 + i * 234
        draw.line((x, 335, x, 1055), fill=GRID, width=2)
    for i in range(6):
        y = 335 + i * 144
        draw.line((72, y, 1008, y), fill=GRID, width=2)
    second = p >= 0.755
    t = (p - 0.755) / 0.22 if second else p / 0.71
    pts = points_at(s["path2"] if second else s["path1"], t)
    if second and len(pts) > 1:
        draw.polygon([(pts[0][0], 1055)] + pts + [(pts[-1][0], 1055)], fill="#373D20")
    if len(pts) > 1:
        draw.line(pts, fill=s["accent"] if second else RED, width=8, joint="curve")
    x, y = pts[-1]
    draw.ellipse((x - 10, y - 10, x + 10, y + 10), fill=PAPER)


@lru_cache(maxsize=1)
def age_background():
    gradient = Image.radial_gradient("L").resize(
        (1080, 1920), Image.Resampling.BILINEAR
    )
    return ImageOps.colorize(gradient, "#FAF9F2", "#CECFC7")


def age(im, draw, p, s):
    im.paste(age_background())
    value = round(s["first"] + (s["last"] - s["first"]) * unit((p - 0.06) / 0.43))
    label(draw, (540, 840), value, 320, INK)
    one, few, many = s["units"]
    ending = abs(value) % 10
    if 11 <= abs(value) % 100 <= 14:
        word = many
    elif ending == 1:
        word = one
    elif 2 <= ending <= 4:
        word = few
    else:
        word = many
    label(draw, (540, 1070), word.upper(), 70, "#666765")


def rate(draw, p, s, language):
    samples, minutes, hours = s["samples"], s["minutes"], s["hours"]
    hourly = samples * 60 / minutes
    accent = s["accent"]
    if s["phase"] == "sample":
        count = min(samples, 1 + math.floor(p * (samples - 1)))
        if samples <= 8:
            step = min(162, 920 // samples)
            for i in range(count):
                x = 540 + (i - (samples - 1) / 2) * step
                draw.polygon(
                    [(x - 58, 630), (x + 58, 630), (x + 43, 825), (x - 43, 825)],
                    fill=PAPER,
                )
                draw.rounded_rectangle(
                    (x - 66, 617, x + 66, 640), radius=8, fill=accent
                )
                draw.polygon(
                    [(x - 53, 690), (x + 53, 690), (x + 49, 751), (x - 49, 751)],
                    fill="#397268",
                )
        else:
            label(draw, (540, 735), count, 260, accent)
        label(
            draw,
            (540, 960),
            f"{minutes} " + ("МИНУТ" if language == "ru" else "MIN"),
            72,
            PAPER,
        )
    elif s["phase"] == "hour":
        periods = 60 / minutes
        if periods.is_integer() and 1 <= periods <= 24:
            for i in range(int(periods)):
                x = 100 + i * 880 / periods
                draw.rounded_rectangle(
                    (x, 480, x + 880 / periods - 5, 546),
                    8,
                    fill=accent if i + 1 <= math.ceil(p * periods) else "#323638",
                )
        label(draw, (540, 693), f"{samples} × {periods:g}", 100, PAPER)
        if p >= 1:
            label(
                draw,
                (540, 925),
                f"{hourly:g} " + ("В ЧАС" if language == "ru" else "/ H"),
                155,
                accent,
            )
    else:
        label(draw, (540, 505), f"{hourly:g} × {hours:g}", 102, PAPER)
        total = hourly * hours
        shown = math.floor(total * ease_out(p)) if p < 1 else total
        label(
            draw,
            (540, 835),
            f"{shown:,.2f}".rstrip("0").rstrip(".").replace(",", " "),
            265,
            accent,
        )
        if p >= 1:
            label(
                draw,
                (540, 1040),
                "ЗА ДЕНЬ" if language == "ru" else "PER DAY",
                66,
                PAPER,
            )
