"""Rebuild the Michelin edit decisions and ink artwork in an unpacked release folder."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from app.application.videos.reference_plan import ReferencePlan
from app.infrastructure.video.reference_graphics import font

SIZE = (720, 1280)
INK = "#763126"
PAPER = "#efe8d8"


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def box(left, top, right, bottom):
    return dict(left=left, top=top, right=right, bottom=bottom)


WHOLE = box(0, 0, 1, 1)


def area(rect, size):
    return box(*(value / size[i % 2] for i, value in enumerate(rect)))


def write_calendar(target, reference):
    # A two-wheel year counter. The incoming digit displaces the outgoing one.
    w, h = SIZE
    sheet = ImageOps.fit(reference, SIZE).filter(ImageFilter.GaussianBlur(10))
    sheet = Image.blend(Image.new("RGB", SIZE, PAPER), sheet, 0.075)
    draw = ImageDraw.Draw(sheet)
    draw.text((64, 280), "ГИД МИШЛЕН", font=font(30), fill=INK)
    draw.line((64, 337, 656, 337), fill=INK, width=2)
    draw.text((64, 720), "ГОД ИЗДАНИЯ", font=font(26), fill=INK)
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "720x1280",
        "-r",
        "30",
        "-i",
        "-",
        "-vf",
        "scale=1080:1920",
        "-an",
        "-c:v",
        "qtrle",
        str(target),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        for i in range(49):
            t = min(1, i / 28)
            value = 1900 + 26 * (t * t * (3 - 2 * t))
            image = sheet.copy()
            y, step = 455, 205
            for col in range(4):
                power = 10 ** (3 - col)
                digit = int(value) // power % 10
                # Higher wheels move only during carry.
                u = max(0, (value % power) - power + 1) if power > 1 else value % 1
                if i >= 28:
                    u = 0
                x = 58 + 151 * col
                strip = sheet.crop((x, y, x + 151, y + step))
                glyph = ImageDraw.Draw(strip)
                for n, offset in ((digit, -u), ((digit + 1) % 10, 1 - u)):
                    glyph.text(
                        (75, step * (0.5 + offset)),
                        str(n),
                        anchor="mm",
                        font=font(187),
                        fill="#36271f",
                    )
                image.paste(strip, (x, y))
            encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("Could not encode calendar")


def prepare(folder):
    assets = json.loads((folder / "assets.json").read_text())
    plan = json.loads((folder / "edit-plan.json").read_text())
    board = json.loads((folder / "storyboard.json").read_text())
    scenes = plan["scenes"]
    assert [(s["start_frame"], s["end_frame"]) for s in scenes] == list(
        zip(
            (0, 39, 143, 226, 250, 328, 354, 405, 451, 500, 572, 619),
            (39, 143, 226, 250, 328, 354, 405, 451, 500, 572, 619, 757),
            strict=True,
        )
    )

    def read(key):
        with Image.open(folder / assets["images"][key]) as source:
            return source.convert("RGB")

    def record(key, pic):
        name = f"images/{key}.png"
        pic.save(folder / name)
        assets["images"][key] = name
        return key

    def shot(n, key, motion, direction, word, start, refs=()):
        scene = scenes[n - 1]
        scene.update(
            direction=direction,
            result_word=word,
            result_frame=plan["words"][word]["start_ms"] * 30 // 1000,
        )
        scene["visual"].update(
            asset=key,
            motion=motion,
            intent=motion["kind"],
            motion_start=start,
            references=list(refs),
            sha256=hashlib.sha256(
                (folder / assets["images"][key]).read_bytes()
            ).hexdigest(),
        )

    cover, page, tyre = (read(k) for k in ("guide-1900", "page-106", "tyre-section"))
    plan["template_version"] = 4
    plan["detail_style"].update(layout="portrait", line_width=8)
    shot(
        2,
        "guide-1900",
        dict(
            kind="zoom",
            pace="slow",
            start_crop=area((91, 0, 665, 1020), cover.size),
            end_crop=area((175, 210, 553, 882), cover.size),
            region=box(0.28, 0.318, 0.72, 0.53),
        ),
        "От верхней дуги GUIDE MICHELIN медленно войти в надпись на обложке. На «книжку» остановиться и дать прочитать строки.",
        10,
        0,
    )
    scenes[1]["visual"]["brief"]["cue"] = "маленькую красную книжку."
    scenes[2]["visual"].update(
        framing="detail", transition=dict(kind="wipe", version=3, frames=10)
    )
    scenes[2]["direction"] = (
        "Фонарь проходит у объектива. За его кромкой сразу движется хроника парижской улицы."
    )
    shot(
        5,
        "page-106",
        dict(
            kind="zoom",
            pace="fast",
            start_crop=area((55, 0, 481, 758), page.size),
            end_crop=area((82, 160, 397, 720), page.size),
            region=area((131, 345, 304, 378), page.size),
        ),
        "Удержать страницу. За восемь кадров войти в Chambly (Oise) и остановиться на слове «адреса».",
        22,
        43,
    )
    points = [
        (453, 435),
        (457, 472),
        (461, 510),
        (472, 519),
        (491, 521),
        (509, 517),
        (528, 503),
        (548, 484),
        (562, 466),
        (578, 464),
        (600, 467),
    ]
    shot(
        7,
        "angouleme",
        dict(
            kind="trace",
            crop=area((293, 73, 675, 752), (952, 758)),
            ink=INK,
            points=[[x / 952, y / 758] for x, y in points],
            reverse=False,
            line="solid",
            illustrative=True,
        ),
        "Провести тонкую линию по видимой дороге на карте Ангулема. Конец на «ездить». Это пример движения по карте.",
        29,
        3,
    )

    paper = Image.new("RGB", SIZE, tyre.getpixel((3, 3)))
    detail = ImageOps.contain(tyre, (754, 655))
    paper.paste(detail, ((720 - detail.width) // 2, 255))
    wheel = record("wheel-study", paper)
    shot(
        8,
        wheel,
        dict(
            kind="highlight",
            crop=WHOLE,
            region=box(0.12, 0.19, 0.86, 0.407),
            mode="dim",
        ),
        "На пике свайпа сменить карту на разрез шины. Слово «шины» выделяет верхнюю дугу мягким переводом фокуса.",
        33,
        9,
    )
    scenes[7]["visual"]["transition"] = dict(kind="swipe", version=3, frames=9)

    # Keep the 1926 editorial notation separate from the photographic evidence of 1900.
    card = Image.new("RGB", SIZE, PAPER)
    extract = ImageOps.fit(page, (720, 540), centering=(0.5, 0.57))
    card.paste(extract)
    dr = ImageDraw.Draw(card)
    dr.text((59, 597), "РЕСТОРАННЫЙ ГИД", font=font(27), fill=INK)
    dr.text((55, 656), "1926", font=font(122), fill=INK)
    before = record("year-before", card)
    old = read("star-key-after").crop((683, 357, 874, 536))
    mark = np.asarray(old).astype(float)
    alpha = Image.fromarray(
        np.uint8(np.clip((mark[:, :, 0] - mark[:, :, 1] - 20) * 3.3, 0, 255))
    )
    alpha = alpha.crop(alpha.getbbox()).resize((122, 122), Image.Resampling.LANCZOS)
    card.paste(INK, (524, 676, 646, 798), alpha)
    after = record("year-after", card)
    shot(
        10,
        before,
        dict(
            kind="compare",
            crop=WHOLE,
            region=box(0.72, 0.52, 0.91, 0.63),
            second_asset=after,
            anchor=[0.5, 0.5],
            second_anchor=[0.5, 0.5],
            second_scale=1,
            transition="wipe",
        ),
        "Страница и год стоят на месте. За семь кадров проявить редакционный знак издания 1926 года; он полностью виден на слове «звезда».",
        44,
        35,
        [after],
    )
    scenes[9]["visual"]["brief"]["subject"] = (
        "Архивная строка и отдельное редакционное обозначение года первой звезды"
    )

    # Isolate the red cover against the photographed dark background, preserving its edges.
    colors = np.asarray(cover).astype(float)
    matte = Image.fromarray(
        np.uint8(np.clip((colors[:, :, 0] - colors[:, :, 1] - 6) * 7, 0, 255))
    )
    # Printed dark letters belong to the book too. Fill between its left and right edge.
    mask = np.array(matte)
    for row in mask:
        indices = np.flatnonzero(row > 110)
        if len(indices) > 1:
            row[indices[0] : indices[-1]] = 255
    cover_rgba = cover.convert("RGBA")
    cover_rgba.putalpha(Image.fromarray(mask).filter(ImageFilter.GaussianBlur(0.7)))
    bg = ImageOps.fit(page, SIZE).filter(ImageFilter.GaussianBlur(3))
    bg = Image.blend(Image.new("RGB", SIZE, PAPER), bg, 0.20).convert("RGBA")
    book = Image.new("RGBA", SIZE)
    cover_rgba.thumbnail((505, 730), Image.Resampling.LANCZOS)
    book.alpha_composite(cover_rgba, ((720 - cover_rgba.width) // 2, 170))
    shadow = Image.new("RGBA", SIZE, (42, 22, 10))
    shadow.putalpha(
        book.getchannel("A")
        .filter(ImageFilter.GaussianBlur(13))
        .point(lambda a: a * 0.26)
    )
    fg = Image.new("RGBA", SIZE)
    fg.alpha_composite(shadow, (6, 10))
    fg.alpha_composite(book)
    photo = record("book-on-page", Image.alpha_composite(bg, fg))
    near = record("book-foreground", fg)
    far = record("book-paper", bg)
    shot(
        11,
        photo,
        dict(
            kind="parallax",
            foreground=near,
            background=far,
            direction="right",
            margin=0.055,
        ),
        "Вернуть обложку целиком. Слабый боковой параллакс отделяет её от архивной бумаги и останавливается на фамилии «Мишлен».",
        47,
        0,
        [near, far],
    )
    scenes[10]["visual"].pop("reuse_scene", None)
    scenes[10]["visual"].update(transition=dict(kind="dissolve", version=3, frames=5))
    scenes[10].pop("return_reveal", None)
    credits = folder / "photo-credits.txt"
    attribution = "Маска фонаря — кадр 04:29 фильма Tears of Steel, © Blender Foundation (2012), кадрирование и альфа-маска Content Mill. https://mango.blender.org/about/ · https://creativecommons.org/licenses/by/3.0/"
    if attribution not in credits.read_text():
        credits.write_text(credits.read_text().rstrip() + "\n\n" + attribution + "\n")
    scenes[8]["direction"] = "Прямой стык на крупные цифры на архивной бумаге. Барабаны прокручивают 1900–1926, на слове «шестом» останавливаются на 1926 и держат значение до конца окна."
    write_calendar(folder / "calendar-years.mov", page)
    ReferencePlan.model_validate(plan)
    board["detail_style"] = plan["detail_style"]
    for s, task in zip(scenes, board["scenes"], strict=True):
        task.update(s)
        task["result_cue"] = plan["words"][s["result_word"]]["text"]
        for field in ("return_reveal",):
            if field not in s:
                task.pop(field, None)
    save_json(folder / "edit-plan.json", plan)
    save_json(folder / "storyboard.json", board)
    save_json(folder / "assets.json", assets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    prepare(parser.parse_args().folder)
