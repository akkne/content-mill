"""Paper calendar, banknote counter, age ruler and editorial title."""

import math

from PIL import Image, ImageDraw

from app.infrastructure.video.reference_graphics import font

from .drawing import disc, fitted, out, phase, smooth, text_at


def calendar(image, t, p):
    first, last = p["first"], p["last"]
    if last < first:
        raise ValueError("Дни календаря должны идти вперёд")
    d = ImageDraw.Draw(image)
    accent = p["accent"]
    # Show a few distinct paper turns even when the interval spans a whole month.
    turns = min(5, last - first)
    position = smooth(phase(t, 0.04, 0.80)) * turns
    index = math.floor(position)
    turn = position - index
    current = first + round((last - first) * index / max(1, turns))
    following = first + round((last - first) * min(turns, index + 1) / max(1, turns))
    top = 384 + round(44 * (1 - out(phase(t, 0, 0.2))))
    bottom = top + 648
    for offset in (24, 16, 8, 0):
        inset = offset // 2
        d.rounded_rectangle(
            (176 + inset, top + offset, 904 - inset, bottom + offset),
            22,
            fill="#EFEBD9",
            outline="#777562",
            width=3,
        )
    d.rounded_rectangle((176, top, 904, top + 139), 21, fill="#A82639")
    d.rectangle((176, top + 100, 904, top + 139), fill="#A82639")
    text_at(d, (540, top + 80), p["header"], 54, "#FFF6EA", 535)
    for x in (259, 821):
        disc(d, x, top + 29, 15, "#3E1F28")
        d.rounded_rectangle((x - 7, top - 29, x + 7, top + 28), 6, fill="#D2CCC0")
        d.line((x - 3, top - 22, x - 3, top + 20), fill="#FFF9EF", width=3)

    def leaf(day):
        face = Image.new("RGBA", (704, 450), "#F5F1DF")
        pen = ImageDraw.Draw(face)
        text_at(pen, (352, 201), day, 302, "#232520", 660)
        pen.line((38, 403, 666, 403), fill="#B2B09E", width=3)
        return face

    y = top + 150
    image.alpha_composite(leaf(following if turn else current), (188, y))
    if turn:
        # Foreshorten the printed leaf around its top edge; the underside catches light.
        height = max(1, round(450 * (1 - smooth(turn))))
        folded = leaf(current).resize((704, height), Image.Resampling.BILINEAR)
        image.alpha_composite(folded, (188, y))
        crease = round(24 * math.sin(math.pi * turn))
        if crease:
            d.polygon(
                [
                    (188, y + height),
                    (892, y + height),
                    (884, y + height + crease),
                    (202, y + height + crease // 2),
                ],
                fill="#B5B19E",
            )
            d.line((190, y + height, 889, y + height), fill="white", width=3)
    d.rounded_rectangle((221, bottom - 33, 859, bottom - 24), 4, fill="#C8C5B2")
    d.rounded_rectangle(
        (221, bottom - 33, 230 + 629 * phase(t), bottom - 24), 4, fill="#45483C"
    )
    # A hand-drawn double pass circles the selected date after the last leaf lands.
    ink = out(phase(t, 0.79, 1))
    if ink:
        points = []
        for i in range(75):
            a = math.radians(-38 + 392 * ink * i / 74)
            x = 540 + 248 * math.cos(a)
            ring_y = y + 200 + 145 * math.sin(a) - 0.07 * (x - 540)
            points.append((x, ring_y))
        d.line(points, fill="#AC3242", width=8, joint="curve")
    d.rounded_rectangle((802, top + 114, 860, top + 120), 3, fill=accent)


def money(image, t, p):
    start, end = p["first"], p["last"]
    if min(start, end) <= 0:
        raise ValueError("Для логарифмического роста суммы должны быть положительными")
    d = ImageDraw.Draw(image)
    accent = p["accent"]
    progress = smooth(phase(t, 0.04, 1))
    cents = start % 1 != 0 or end % 1 != 0
    scale = 100 if cents else 1
    first, last = round(start * scale), round(end * scale)
    exact = math.exp(math.log(start) + math.log(end / start) * progress) * scale
    if progress == 0:
        exact = first
    elif progress == 1:
        exact = last
    value = math.floor(exact)

    def amount(n):
        number = f"{n // 100:,}.{n % 100:02d}" if cents else f"{n:,}"
        return p.get("prefix", "") + number.replace(",", " ")

    # Engraved borders move against each other as the note slides into registration.
    y = 520 + round(60 * (1 - out(phase(t, 0, 0.24))))
    d.rounded_rectangle((82, y + 12, 998, y + 442), 30, fill="#151B1B")
    d.rounded_rectangle(
        (80, y, 996, y + 430), 30, fill="#1E3029", outline="#94A28B", width=4
    )
    d.rounded_rectangle((98, y + 18, 978, y + 412), 18, outline="#516356", width=2)
    for base in (60, 368):
        for line in range(5):
            points = [
                (
                    x,
                    y
                    + base
                    + line * 3
                    + 12 * math.sin((x - 110) / 34 + line * 0.57 + progress * 4),
                )
                for x in range(114, 969, 7)
            ]
            d.line(points, fill="#647967", width=2)
    # Anchor the nominal width to both endpoints to prevent digits resizing mid-count.
    widest = max((amount(first), amount(last)), key=lambda s: font(164).getlength(s))
    face = fitted(widest, 164, 804)
    # Digits roll through a common aperture. A higher wheel moves only on a carry.
    shown = amount(value)
    window = Image.new("RGBA", (832, 160))
    pen = ImageDraw.Draw(window)
    left = (window.width - face.getlength(shown)) / 2
    digits = sum(char.isdecimal() for char in shown[len(p.get("prefix", "")) :])
    prefix_length = len(p.get("prefix", ""))
    for i, char in enumerate(shown):
        width = face.getlength(char)
        shift = 0
        if i >= prefix_length and char.isdecimal():
            digits -= 1
            place = 10**digits
            if value % place == place - 1:
                shift = round(160 * smooth(exact - value))
        pen.text(
            (left + width / 2, 80 - shift), char, font=face, anchor="mm", fill=accent
        )
        if shift:
            pen.text(
                (left + width / 2, 240 - shift),
                str((int(char) + 1) % 10),
                font=face,
                anchor="mm",
                fill=accent,
            )
        left += width
    image.alpha_composite(window, (124, y + 131))
    rail_y = y + 314
    d.line((144, rail_y, 932, rail_y), fill="#687D6F", width=3)
    x = 144 + 788 * progress
    for i in range(33):
        tick = 144 + 788 * i / 32
        d.line(
            (tick, rail_y - 6, tick, rail_y + (16 if i % 4 == 0 else 6)),
            fill=accent if tick <= x else "#829080",
            width=3,
        )
    d.polygon(
        [(x - 8, rail_y - 19), (x + 8, rail_y - 19), (x, rail_y - 8)], fill="#F4F1DB"
    )


def age(image, t, p):
    d = ImageDraw.Draw(image)
    first, last = p["first"], p["last"]
    position = first + (last - first) * smooth(t)
    value = round(position)
    one, few, many = p["units"]
    suffix = abs(value) % 10
    word = many
    if not 11 <= abs(value) % 100 <= 14:
        if suffix == 1:
            word = one
        elif 2 <= suffix <= 4:
            word = few
    accent = p["accent"]
    # A continuous strip runs under a fixed index, like a mechanical scale.
    d.rounded_rectangle(
        (110, 840, 970, 996), 20, fill="#23282A", outline="#777B74", width=3
    )
    d.line((140, 883, 940, 883), fill="#6A726D", width=2)
    for year in range(math.floor(position) - 9, math.ceil(position) + 10):
        x = 540 + (year - position) * 51
        if not 155 <= x <= 925 or year < min(first, last) or year > max(first, last):
            continue
        major = year % 5 == 0
        d.line(
            (x, 884, x, 884 + (31 if major else 15)),
            fill="#F2EEDE",
            width=4 if major else 2,
        )
        if major:
            text_at(d, (x, 948), year, 26, "#E4E2D6", 74)
    d.polygon([(525, 855), (555, 855), (540, 881)], fill=accent)
    d.line((540, 885, 540, 916), fill=accent, width=4)
    text_at(
        d,
        (540, 590 + 30 * (1 - out(phase(t, 0, 0.22)))),
        value,
        245,
        "#F5F0DC",
        780,
        italic=True,
    )
    label = word.upper()
    face = fitted(label, 45, 650)
    half = face.getlength(label) / 2 + 29
    d.rounded_rectangle((540 - half, 739, 540 + half, 812), 36, fill=accent)
    d.text((540, 774), label, font=face, fill="#151916", anchor="mm")


def statement(image, t, p):
    d = ImageDraw.Draw(image)
    accent = p["accent"]
    # A compositor's asterisk spins to a stop before the headline clears the mask.
    x, y = 170, 515
    spin = out(phase(t, 0, 0.48))
    radius = 13 + 43 * spin
    for i in range(8):
        angle = i * math.pi / 4 + (1 - spin) * 1.3
        d.line(
            (x, y, x + radius * math.cos(angle), y + radius * math.sin(angle)),
            fill=accent,
            width=14,
        )
    d.line((250, y, 250 + 694 * out(phase(t, 0.05, 0.54)), y), fill="#E4DECB", width=4)
    band = Image.new("RGBA", (878, 238))
    pen = ImageDraw.Draw(band)
    lift = out(phase(t, 0.10, 0.72))
    text_at(
        pen,
        (5, 115 + round(238 * (1 - lift))),
        p["title"],
        191,
        "#FFF7E5",
        850,
        anchor="lm",
    )
    image.alpha_composite(band, (110, 575))
    edge = out(phase(t, 0.28, 0.84))
    d.polygon(
        [(112, 829), (112 + 820 * edge, 822), (112 + 810 * edge, 838), (112, 845)],
        fill=accent,
    )
    if p.get("detail"):
        strip = Image.new("RGBA", (870, 150))
        pen = ImageDraw.Draw(strip)
        detail = out(phase(t, 0.45, 1))
        text_at(
            pen,
            (4, 69 + round(150 * (1 - detail))),
            p["detail"],
            76,
            "#E6DFCC",
            848,
            anchor="lm",
            italic=True,
        )
        image.alpha_composite(strip, (110, 860))
