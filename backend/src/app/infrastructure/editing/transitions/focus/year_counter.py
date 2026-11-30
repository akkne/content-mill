"""Render the two-wheel year layer used in the Michelin edit."""

import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from app.infrastructure.video.reference_graphics import font

SIZE = (720, 1280)
INK = "#763126"
PAPER = "#efe8d8"


def write_calendar(target, reference):
    # A two-wheel year counter. The incoming digit displaces the outgoing one.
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
