"""Exploded share, paired traces, comparison bars and a folding unit matrix."""

import math

from PIL import ImageDraw

from .drawing import disc, out, phase, smooth, text_at


def share(image, t, p):
    d = ImageDraw.Draw(image)
    percent = p["percent"]
    if not 0 <= percent <= 100:
        raise ValueError("percent должен быть от 0 до 100")
    accent = p["accent"]
    sweep = smooth(phase(t, 0, 0.80))
    lift = out(phase(t, 0.48, 1))
    arc = percent * 3.6 * sweep
    mid = math.radians(-90 + arc / 2)
    dx, dy = (
        (56 * lift * math.cos(mid), 42 * lift * math.sin(mid))
        if 0 < percent < 100
        else (0, 0)
    )

    # Oblique projection: the circular face and its sidewall share the same angle.
    def wedge(x, y, start, span, top, side):
        if span <= 0:
            return
        box = (x - 305, y - 243, x + 305, y + 243)
        for depth in range(37, 0, -4):
            d.pieslice(
                (box[0], box[1] + depth, box[2], box[3] + depth),
                start,
                start + span,
                fill=side,
            )
        d.pieslice(box, start, start + span, fill=top)

    x, y = 525, 681
    wedge(x, y, -90 + arc, 360 - arc, "#626967", "#2B3738")
    wedge(x + dx, y + dy, -90, arc, accent, "#5F6749")
    # Etched witness marks move with the slice instead of sliding across its face.
    for i in range(60):
        a = i * 6
        on_slice = a < arc
        theta = math.radians(a - 90)
        cx = x + (dx if on_slice else 0)
        cy = y + (dy if on_slice else 0)
        k = 0.92 if i % 5 == 0 else 0.96
        d.line(
            (
                cx + k * 294 * math.cos(theta),
                cy + k * 233 * math.sin(theta),
                cx + 294 * math.cos(theta),
                cy + 233 * math.sin(theta),
            ),
            fill="#39433B" if on_slice else "#A9AEA4",
            width=3,
        )
    read = out(phase(t, 0.27, 1))
    by = 1071 + round(22 * (1 - read))
    d.line((214, by, 214 + 164 * read, by), fill="#8D948B", width=3)
    d.line((866 - 164 * read, by, 866, by), fill="#8D948B", width=3)
    text_at(
        d,
        (540, by),
        f"{percent:g}%" if sweep == 1 else f"{percent * sweep:.0f}%",
        88,
        "#F7F1DE",
        300,
    )


def paths(image, t, p):
    d = ImageDraw.Draw(image)
    accent = p["accent"]
    l, r, top, bottom = 151, 926, 535, 1037
    d.rounded_rectangle(
        (94, 347, 986, 1112), 27, fill="#1D2527", outline="#596464", width=3
    )
    text_at(d, (144, 418), p["unit"], 56, "#F3EFDF", 440, anchor="lm")
    text_at(d, (935, 420), p["period"], 37, "#DBD9CB", 310, anchor="rm", italic=True)
    for i in range(6):
        x = l + (r - l) * i / 5
        d.line((x, top, x, bottom), fill="#404B4C", width=2)
    for i in range(5):
        y = top + (bottom - top) * i / 4
        d.line((l, y, r, y), fill="#4D5959", width=2)

    def trace(values, progress, color):
        if len(values) < 2 or not all(0 <= v <= 1 for v in values):
            raise ValueError(
                "Каждая траектория содержит не меньше двух точек от 0 до 1"
            )

        def xy(i, v):
            return (l + (r - l) * i / (len(values) - 1), bottom - (bottom - top) * v)

        stop = progress * (len(values) - 1)
        whole = int(stop)
        points = [xy(i, values[i]) for i in range(whole + 1)]
        if whole + 1 < len(values):
            points.append(
                xy(
                    stop,
                    values[whole]
                    + (values[whole + 1] - values[whole]) * (stop - whole),
                )
            )
        if len(points) > 1:
            d.line(points, fill="#151B1C", width=13, joint="curve")
            d.line(points, fill=color, width=7, joint="curve")
        x, y = points[-1]
        for point in points[: whole + 1]:
            disc(d, *point, 5, color)
        disc(d, x, y, 12, color)
        disc(d, x, y, 5, "#202B2C")

    a = smooth(phase(t, 0.02, 0.56))
    b = smooth(phase(t, 0.40, 1))
    cursor = l + (r - l) * (b if t >= 0.40 else a)
    if 0 < t < 1:
        for y in range(top, bottom, 26):
            d.line((cursor, y, cursor, min(bottom, y + 12)), fill="#89928A", width=3)
    trace(p["path1"], a, "#EE987D")
    if t >= 0.40:
        trace(p["path2"], b, accent)


def bars(image, t, p):
    d = ImageDraw.Draw(image)
    values = p["values"][:5]
    labels = p["labels"]
    if not values:
        return
    accent = p["accent"]
    low, high = min(0, min(values)), max(0, max(values))
    left, right = 129, 948
    scale = (right - left) / (high - low or 1)
    origin = left - low * scale
    peak = max(values)
    row = 147
    top = 740 - len(values) * row / 2
    for i, value in enumerate(values):
        start = i * 0.085
        reveal = smooth(phase(t, start, 1 - (len(values) - 1 - i) * 0.085))
        shown = str(value) if reveal == 1 else f"{value * reveal:.0f}"
        y = top + i * row
        text_at(d, (127, y + 26), labels[i], 41, "#EFEBDD", 620, anchor="lm")
        text_at(
            d,
            (946, y + 26),
            shown,
            47,
            accent if value == peak else "#EFEBDD",
            212,
            anchor="rm",
        )
        d.rounded_rectangle((left, y + 66, right, y + 106), 7, fill="#343E40")
        for tick in range(1, 10):
            x = left + (right - left) * tick / 10
            d.line((x, y + 69, x, y + 103), fill="#596363", width=2)
        x = origin + value * scale * reveal
        width = abs(x - origin)
        if low < 0:
            d.line((origin, y + 62, origin, y + 110), fill="#A0AAA1", width=3)
        if width > 1:
            begin, end = sorted((origin, x))
            d.rounded_rectangle(
                (begin, y + 66, end, y + 106),
                min(7, width / 2),
                fill=accent if value == peak else "#CCCBB6",
            )
            # Short diagonal cuts on the leading end follow the moving fill.
            for j in range(3):
                mark = x + (1 if value < 0 else -1) * (13 + 15 * j)
                if begin + 9 <= mark <= end - 3:
                    d.line((mark, y + 73, mark - 8, y + 98), fill="#4E584C", width=3)
            d.line((x, y + 59, x, y + 113), fill="#F4F2DE", width=4)


def grid(image, t, p):
    d = ImageDraw.Draw(image)
    total = max(1, min(100, int(p["total"])))
    count = max(0, min(total, int(p["count"])))
    accent = p["accent"]
    cols = min(10, total)
    rows = math.ceil(total / cols)
    pitch = min(81, 600 / rows)
    size = pitch * 0.77
    left = 540 - (cols - 1) * pitch / 2
    top = 749 - (rows - 1) * pitch / 2
    progress = smooth(phase(t, 0.05, 1))
    # Each tile folds on its horizontal hinge. The front appears after the edge passes.
    for i in range(total):
        row, col = divmod(i, cols)
        x, y = left + col * pitch, top + row * pitch
        half = size / 2
        d.rounded_rectangle(
            (x - half, y - half, x + half, y + half),
            6,
            fill="#323C3D",
            outline="#64706D",
            width=2,
        )
        flip = phase(progress * (count + 2) - i, 0, 3) if i < count else 0
        if flip:
            h = half * max(0.04, abs(math.cos(math.pi * flip)))
            d.rounded_rectangle(
                (x - half, y - h, x + half, y + h),
                min(5, h),
                fill=accent if flip >= 0.5 else "#C8C8B2",
            )
            d.line((x - half + 3, y, x + half - 3, y), fill="#6D7659", width=2)
    line = top + (rows - 1) * pitch + size / 2 + 49
    d.line((139, line, 941, line), fill="#56625E", width=3)
    shown = min(count, max(0, math.floor(progress * (count + 2) - 0.5)))
    text_at(d, (140, line + 64), shown, 88, accent, 365, anchor="lm")
    text_at(
        d, (937, line + 64), f"/ {total}", 58, "#EEEADA", 365, anchor="rm", italic=True
    )
