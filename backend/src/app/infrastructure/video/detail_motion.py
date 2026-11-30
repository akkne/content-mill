"""Render the approved source-space geometry before the shared caption pass."""

from itertools import pairwise
from math import dist

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from app.application.videos.detail_motion import companions
from app.infrastructure.video.asset_preview import check_size
from app.infrastructure.video.reference_graphics import font

STAGE = (952, 1100)


def original(path):
    with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as source:
        check_size(*source.size)
        return ImageOps.exif_transpose(source).convert("RGBA")


def pixels(box, size):
    w, h = size
    return tuple(
        v * extent for v, extent in zip(box.edges(), (w, h, w, h), strict=True)
    )


def interpolate(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b, strict=True))


def fit_box(pic, box):
    l, t, r, b = box
    scale = min(STAGE[0] / (r - l), STAGE[1] / (b - t))
    size = (max(1, round((r - l) * scale)), max(1, round((b - t) * scale)))
    return pic.resize(size, Image.Resampling.BICUBIC, box=box)


def path_prefix(points, t):
    lengths = [dist(a, b) for a, b in pairwise(points)]
    remaining = sum(lengths) * t
    visible = [points[0]]
    for end, length in zip(points[1:], lengths, strict=True):
        if length and remaining < length:
            visible.append(interpolate(visible[-1], end, remaining / length))
            break
        visible.append(end)
        remaining -= length
    return visible


class DetailPicture:
    def __init__(self, source, motion, assets, style, language):
        self.source = original(source)
        self.motion = motion
        self.style = style
        self.language = language
        self.extra = [original(assets[key]) for key in companions(motion)]
        self.fallback = False
        w, h = self.source.size
        if motion.kind == "parallax":
            fg, bg = self.extra
            self.fallback = (
                fg.size != self.source.size
                or bg.size != self.source.size
                or fg.getchannel("A").getextrema() != (0, 255)
                or bg.getchannel("A").getextrema()[0] != 255
                or motion.margin < style.amplitude
            )
        if motion.kind == "compare":
            sw, sh = self.extra[0].size
            scale = sw / w / motion.second_scale
            ax, ay = motion.anchor
            bx, by = motion.second_anchor
            l, t, r, b = pixels(motion.crop, (w, h))
            self.second_box = (
                bx * sw + (l - ax * w) * scale,
                by * sh + (t - ay * h) * scale,
                bx * sw + (r - ax * w) * scale,
                by * sh + (b - ay * h) * scale,
            )
            l, t, r, b = self.second_box
            if l < -1e-6 or t < -1e-6 or r > sw + 1e-6 or b > sh + 1e-6:
                raise ValueError(
                    "The aligned second view does not cover the comparison crop"
                )
            self.second_box = max(0, l), max(0, t), min(sw, r), min(sh, b)
        # Static source crops, registration and selective blur are independent of time.
        if hasattr(motion, "crop"):
            box = pixels(motion.crop, self.source.size)
            self.base = fit_box(self.source, box)
            if motion.kind == "highlight" and motion.mode == "dim":
                self.dimmed = ImageEnhance.Brightness(
                    self.base.filter(ImageFilter.GaussianBlur(4))
                ).enhance(0.46)
            if motion.kind == "compare":
                self.second = self.extra[0].resize(
                    self.base.size, Image.Resampling.BICUBIC, box=self.second_box
                )

    def point(self, xy):
        crop = self.motion.crop
        return (
            (xy[0] - crop.left) / (crop.right - crop.left) * self.base.width,
            (xy[1] - crop.top) / (crop.bottom - crop.top) * self.base.height,
        )

    def render(self, t):
        if self.style.easing == "smooth":
            t = t * t * (3 - 2 * t)
        elif self.style.easing == "ease_out":
            t = 1 - (1 - t) ** 3
        m = self.motion
        w, h = self.source.size
        if m.kind == "zoom":
            box = interpolate(
                pixels(m.start_crop, (w, h)), pixels(m.end_crop, (w, h)), t
            )
            return fit_box(self.source, box)
        if m.kind == "parallax":
            margin = m.margin
            crop = (margin * w, margin * h, (1 - margin) * w, (1 - margin) * h)
            if self.fallback:
                return fit_box(self.source, interpolate((0, 0, w, h), crop, t))
            dx, dy = {"left": (-w, 0), "right": (w, 0), "up": (0, -h), "down": (0, h)}[
                m.direction
            ]

            def layer(pic, amount):
                shift = (dx * amount, dy * amount) * 2
                return fit_box(
                    pic, tuple(a - b for a, b in zip(crop, shift, strict=True))
                )

            fg, bg = self.extra
            shift = self.style.amplitude * t
            return Image.alpha_composite(layer(bg, -0.25 * shift), layer(fg, shift))
        pic = self.base.copy()
        draw = ImageDraw.Draw(pic)
        color, width = self.style.accent, self.style.line_width
        if m.kind == "highlight":
            r = m.region
            l, top = self.point((r.left, r.top))
            right, b = self.point((r.right, r.bottom))
            if m.mode == "dim":
                mask = Image.new("L", pic.size, round(255 * t))
                ImageDraw.Draw(mask).rectangle((l, top, right, b), fill=0)
                pic.paste(self.dimmed, mask=mask)
            elif t and m.mode == "marker":
                mark = Image.new("RGBA", pic.size)
                ImageDraw.Draw(mark).rectangle(
                    (l, top, l + (right - l) * t, b), fill=color + "65"
                )
                pic.alpha_composite(mark)
            elif t:
                outline = Image.new("RGBA", pic.size)
                ImageDraw.Draw(outline).rounded_rectangle(
                    (l, top, right, b), radius=width, outline=color, width=width
                )
                pic = Image.blend(pic, Image.alpha_composite(pic, outline), t)
        elif m.kind == "trace":
            points = [
                self.point(p) for p in (m.points[::-1] if m.reverse else m.points)
            ]
            visible = path_prefix(points, t)
            if m.line == "solid":
                draw.line(visible, fill=color, width=width, joint="curve")
            else:
                offset = 0.0
                for a, b in pairwise(visible):
                    length = dist(a, b)
                    while offset < length:
                        draw.circle(
                            interpolate(a, b, offset / length), width / 2, fill=color
                        )
                        offset += 2 * width
                    offset -= length
            draw.circle(visible[-1], width * 1.25, fill=color)
            if m.illustrative:
                label = "ИЛЛЮСТРАЦИЯ" if self.language == "ru" else "ILLUSTRATION"
                face = font(33)
                draw.rectangle((8, 8, 30 + face.getlength(label), 60), fill="#202328")
                draw.text((18, 15), label, font=face, fill="white")
        elif m.kind == "compare":
            if t >= 1:
                return self.second
            if m.transition == "wipe" and t:
                edge = round(pic.width * t)
                if edge:
                    pic.paste(self.second.crop((0, 0, edge, pic.height)), (0, 0))
        return pic

    def draw(self, frame, progress):
        picture = self.render(progress)
        frame.paste(
            picture,
            ((frame.width - picture.width) // 2, 790 - picture.height // 2),
            picture,
        )
