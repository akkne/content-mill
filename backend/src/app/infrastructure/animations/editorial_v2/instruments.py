"""Segmented ring, mechanical gauge, relay timeline and rate calculation."""

import math

from PIL import Image, ImageDraw

from .drawing import disc, out, phase, polar, smooth, text_at


def ring(image, t, p):
    d = ImageDraw.Draw(image)
    accent = p["accent"]
    x, y = 540, 741
    value = p["percent"] * smooth(t)
    angle = -90 + 3.6 * value
    # The outer graduation and the inner luminous band run on different radii.
    disc(d, x, y, 318, "#1E2628", "#596466", 4)
    disc(d, x, y, 296, None, "#465253", 2)
    for i in range(100):
        a = -90 + 3.6 * i
        major = i % 5 == 0
        d.line(
            (*polar(x, y, 302 if major else 309, a), *polar(x, y, 316, a)),
            fill="#C5C6B9" if major else "#687674",
            width=4 if major else 2,
        )
    for i in range(40):
        a = -90 + 9 * i
        bounds = (x - 281, y - 281, x + 281, y + 281)
        d.arc(bounds, a, a + 7, fill="#475352", width=33)
        if a < angle:
            d.arc(bounds, a, min(a + 7, angle), fill=accent, width=33)
    head = polar(x, y, 265, angle)
    disc(d, *head, 15, "#F7F1DC")
    disc(d, *head, 7, accent)
    # A thin echo arcs behind the travelling head and catches up on arrival.
    tail = 33 * math.sin(math.pi * t)
    if tail > 0.2:
        d.arc(
            (x - 234, y - 234, x + 234, y + 234),
            max(-90, angle - tail),
            angle,
            fill="#E4E2CF",
            width=5,
        )
    text_at(
        d, (x, y - 9), f"{value:g}" if t == 1 else f"{value:.0f}", 142, "#F8F3DE", 388
    )
    text_at(d, (x, y + 105), "%", 54, accent, 130, italic=True)


def dial(image, t, p):
    d = ImageDraw.Draw(image)
    accent = p["accent"]
    x, y = 540, 764
    disc(d, x, y, 337, "#171E20", "#6D7772", 6)
    disc(d, x, y, 321, "#2C3434", "#D4D1BC", 3)
    # Four recessed fasteners, a chapter ring and a separate counterweight.
    for a in (45, 135, 225, 315):
        sx, sy = polar(x, y, 328, a)
        disc(d, sx, sy, 7, "#A7AB9E")
        d.line((sx - 3, sy + 3, sx + 3, sy - 3), fill="#454B46", width=2)
    value = p["percent"] * smooth(phase(t, 0, 0.98))
    angle = 150 + value * 2.4
    for i in range(51):
        a = 150 + 4.8 * i
        major = i % 5 == 0
        d.line(
            (*polar(x, y, 260 if major else 277, a), *polar(x, y, 293, a)),
            fill=accent if a <= angle else "#ABAFA3",
            width=6 if major else 3,
        )
    for mark in (0, 25, 50, 75, 100):
        point = polar(x, y, 228, 150 + 2.4 * mark)
        text_at(d, point, mark, 29, "#E5E3D0", 84)

    def hand(a, dx, dy, color):
        cx, cy = x + dx, y + dy
        d.polygon(
            [
                polar(cx, cy, 254, a),
                polar(cx, cy, 12, a + 90),
                polar(cx, cy, 58, a + 180),
                polar(cx, cy, 12, a - 90),
            ],
            fill=color,
        )

    hand(angle, 4, 11, "#151C1E")
    hand(angle, 0, 0, "#F4EECE")
    d.line((*polar(x, y, 40, angle), *polar(x, y, 230, angle)), fill="#AD7957", width=4)
    disc(d, x, y, 27, "#BEC1AD", "#101718", 4)
    disc(d, x, y, 13, "#3C4845")
    d.rounded_rectangle(
        (391, 865, 689, 974), 15, fill="#161F21", outline="#5E6862", width=3
    )
    text_at(
        d, (540, 918), f"{value:g}%" if t == 1 else f"{value:.0f}%", 64, accent, 260
    )


def milestones(image, t, p):
    d = ImageDraw.Draw(image)
    labels = p["labels"][:5]
    if not labels:
        return
    accent = p["accent"]
    first_y = 742 - 77 * (len(labels) - 1)
    last_y = first_y + 154 * (len(labels) - 1)
    stop = phase(t, 0.05, 0.80) * (len(labels) - 1)
    head = first_y + 154 * stop
    d.line((183, first_y, 183, last_y), fill="#475151", width=6)
    d.line((183, first_y, 183, head), fill=accent, width=8)
    for i, label in enumerate(labels):
        y = first_y + 154 * i
        hit = 0.05 + 0.75 * i / max(1, len(labels) - 1)
        local = phase(t, hit, hit + 0.20)
        enter = out(local)
        pulse = math.sin(math.pi * local)
        disc(d, 183, y, 22, "#202B2C", "#738079", 4)
        if t >= hit:
            disc(d, 183, y, 14 + 10 * enter, accent)
            if local > 0.35:
                # The check draws through the contact point when the pulse subsides.
                step = phase(local, 0.35, 1)
                d.line((170, y, 179, y + 9), fill="#222B25", width=5)
                d.line(
                    (179, y + 9, 179 + 18 * step, y + 9 - 21 * step),
                    fill="#222B25",
                    width=5,
                )
            if pulse > 0.02:
                disc(d, 183, y, 23 + 19 * pulse, None, "#CAD1B4", 3)
        x = 258 + int(37 * (1 - enter))
        d.line((x, y + 52, x + 631 * enter, y + 52), fill="#48534F", width=3)
        text_at(
            d, (x, y), label, 58, "#F6F1DF" if t >= hit else "#919A95", 647, anchor="lm"
        )
    if 0 < stop < len(labels) - 1:
        disc(d, 183, head, 7, "#F5F1E3")


def rate(image, t, p):
    d = ImageDraw.Draw(image)
    accent = p["accent"]
    samples, minutes, hours = p["samples"], p["minutes"], p["hours"]
    ru = p["language"] == "ru"
    hourly = samples * 60 / minutes
    d.rounded_rectangle(
        (112, 452, 968, 1058), 24, fill="#222C2A", outline="#627168", width=3
    )
    d.line((153, 794, 927, 794), fill="#667269", width=3)
    if p["phase"] == "sample":
        if 1 <= samples <= 8:
            pitch = min(148, 755 / samples)
            for i in range(samples):
                x = 540 + (i - (samples - 1) / 2) * pitch
                w = min(47, pitch * 0.36)
                fill = out(phase(t * samples - i))
                y = 700
                d.polygon(
                    [
                        (x - w, y - 112),
                        (x + w, y - 112),
                        (x + 0.76 * w, y),
                        (x - 0.76 * w, y),
                    ],
                    fill="#899388",
                )
                if fill:
                    h = 101 * fill
                    w2 = w * (0.76 + 0.22 * fill)
                    d.polygon(
                        [
                            (x - w2, y - h),
                            (x + w2, y - h),
                            (x + 0.76 * w, y),
                            (x - 0.76 * w, y),
                        ],
                        fill=accent,
                    )
                d.line(
                    (x - w - 3, y - 113, x + w + 3, y - 113), fill="#F0EAD3", width=8
                )
        else:
            text_at(d, (540, 630), round(samples * smooth(t)), 125, accent)
        text_at(
            d, (540, 902), f"{minutes:g} " + ("МИН" if ru else "MIN"), 72, "#F4EEDB"
        )
    else:
        periods = 60 / minutes
        by_hour = p["phase"] == "hour"
        first, second = (samples, periods) if by_hour else (hourly, hours)
        product = first * second
        # A time strip partitions the observed hour or workday; retain fractions in the equation.
        slots = max(1, min(24, round(second)))
        progress = smooth(phase(t, 0, 0.82))
        for i in range(slots):
            x = 155 + i * 770 / slots
            right = x + 770 / slots - 5
            d.rounded_rectangle((x, 530, right, 576), 6, fill="#46544D")
            extent = phase(slots * progress - i) * (right - x)
            if extent >= 1:
                d.rounded_rectangle(
                    (x, 530, x + extent, 576), min(6, extent / 2), fill=accent
                )
        text_at(d, (540, 679), f"{first:g} × {second:g}", 91, "#F3EFDD", 745)
        # Print the complete equation result through a slit as the last intervals fill.
        reveal = out(phase(t, 0.42, 1))
        shown = f"{product:,.2f}".rstrip("0").rstrip(".").replace(",", " ")
        unit = (
            ("В ЧАС" if ru else "/ H") if by_hour else ("ЗА ДЕНЬ" if ru else "PER DAY")
        )
        paper = Image.new("RGBA", (780, 218))
        pen = ImageDraw.Draw(paper)
        feed = round(218 * (1 - reveal))
        text_at(pen, (390, 78 + feed), shown, 122, accent, 730)
        text_at(pen, (390, 178 + feed), unit, 40, "#DBDFCF", 720)
        image.alpha_composite(paper, (150, 812))
