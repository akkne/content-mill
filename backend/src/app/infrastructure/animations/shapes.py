"""Additional parameterized artwork, authored in the same Python contract as project templates."""

import math

from PIL import ImageDraw

from app.infrastructure.video.reference_graphics import font


def ring(image, frame, frames, result_frame, params):
    draw = ImageDraw.Draw(image)
    t = min(1, frame / max(1, result_frame)) if result_frame else 1
    value = params["percent"] * (1 - (1 - t) ** 3)
    box = (215, 370, 865, 1020)
    draw.ellipse(box, outline="#40444B", width=34)
    draw.arc(box, -90, -90 + value * 3.6, fill=params["accent"], width=34)
    draw.text((540, 690), f"{value:.0f}%", font=font(142), fill="white", anchor="mm")


def bars(image, frame, frames, result_frame, params):
    draw = ImageDraw.Draw(image)
    t = min(1, frame / max(1, result_frame)) if result_frame else 1
    values = params["values"][:5]
    for i, value in enumerate(values):
        y = 450 + 150 * i
        x = 102 + int(
            740 * value / max(1, max(values)) * min(1, max(0, 1.5 * t - 0.1 * i))
        )
        draw.text(
            (102, y - 16), params["labels"][i], font=font(48), fill="white", anchor="ls"
        )
        draw.rounded_rectangle(
            (102, y, max(103, x), y + 42), radius=16, fill=params["accent"]
        )
        draw.text(
            (x + 12, y + 20), str(value), font=font(40), fill="white", anchor="lm"
        )


def milestones(image, frame, frames, result_frame, params):
    draw = ImageDraw.Draw(image)
    labels = params["labels"][:5]
    t = min(1, frame / max(1, result_frame)) if result_frame else 1
    stop = t * max(0, len(labels) - 1)
    draw.line((170, 410, 170, 410 + 170 * (len(labels) - 1)), fill="#424750", width=8)
    draw.line((170, 410, 170, 410 + 170 * stop), fill=params["accent"], width=12)
    for i, label in enumerate(labels):
        y = 410 + i * 170
        color = params["accent"] if i <= stop else "#656A70"
        draw.ellipse((144, y - 26, 196, y + 26), fill=color)
        draw.text((240, y), label, font=font(64), fill=color, anchor="lm")


def grid(image, frame, frames, result_frame, params):
    draw = ImageDraw.Draw(image)
    total = max(1, min(100, int(params["total"])))
    t = min(1, frame / max(1, result_frame)) if result_frame else 1
    filled = round(t * min(total, params["count"]))
    for i in range(total):
        row, col = divmod(i, 10)
        x, y = 112 + 87 * col, 335 + 87 * row
        draw.rounded_rectangle(
            (x, y, x + 70, y + 70),
            radius=12,
            fill=params["accent"] if i < filled else "#383C41",
        )
    draw.text(
        (540, 1300), f"{filled} / {total}", font=font(82), fill="white", anchor="mm"
    )


def dial(image, frame, frames, result_frame, params):
    draw = ImageDraw.Draw(image)
    t = min(1, frame / max(1, result_frame)) if result_frame else 1
    angle = math.radians(150 + 240 * t * params["percent"] / 100)
    draw.arc((200, 370, 880, 1050), 150, 390, fill="#474953", width=24)
    draw.arc(
        (200, 370, 880, 1050), 150, math.degrees(angle), fill=params["accent"], width=24
    )
    draw.line(
        (540, 710, 540 + 268 * math.cos(angle), 710 + 268 * math.sin(angle)),
        fill="white",
        width=14,
    )
    draw.ellipse((516, 686, 564, 734), fill=params["accent"])
    draw.text(
        (540, 1010),
        f"{round(t * params['percent'])}%",
        font=font(95),
        fill="white",
        anchor="mm",
    )
