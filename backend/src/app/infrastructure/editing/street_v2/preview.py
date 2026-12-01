"""Render street-footage gallery clips with the editor's Pillow motion renderer."""

import argparse
import json
import subprocess
from importlib.resources import files
from itertools import islice
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageOps

from app.application.videos.detail_motion import DetailStyle
from app.application.videos.reference_plan import Card
from app.infrastructure.video.detail_motion import DetailPicture, pixels

PACKAGE = Path(str(files("app.infrastructure.editing.street_v2")))
FOOTAGE = PACKAGE.parent / "transitions/v3/footage"
SIZE = (540, 960)
STYLE = DetailStyle(layout="portrait", accent="#FFC858", line_width=7, amplitude=0.045)


def catalog():
    return json.loads((PACKAGE / "catalog.json").read_text())


def frames(clip):
    path = (
        PACKAGE / "assets/bridge_long.mp4"
        if clip == "bridge_long"
        else FOOTAGE / (clip + ".mp4")
    )
    with av.open(str(path)) as video:
        for frame in video.decode(video=0):
            yield frame.to_image().convert("RGBA")


def street_map(points):
    """Illustrative street plan, drawn at twice its displayed resolution."""
    size = (880, 400)
    pic = Image.new("RGBA", size, "#E4E7D7")
    draw = ImageDraw.Draw(pic)

    def xy(line):
        return [(round(x * size[0]), round(y * size[1])) for x, y in line]

    for col in range(-1, 7):
        x = col * 0.19
        draw.line(xy([(x, 0), (x + 0.25, 1)]), fill="#F9F7EE", width=15)
    for row in range(5):
        y = row * 0.27
        draw.line(xy([(0, y + 0.25), (1, y - 0.32)]), fill="#FBF8EE", width=16)
    canal = xy([(-0.05, 0.26), (0.25, 0.36), (0.58, 0.68), (1.05, 0.78)])
    draw.line(canal, fill="#A0BBB7", width=64, joint="curve")
    draw.line(canal, fill="#ADCDCA", width=55, joint="curve")
    route = xy(points)
    draw.line(route, fill="#C1BCA9", width=24, joint="curve")
    draw.line(route, fill="#FFF9E6", width=17, joint="curve")
    for x, y in (route[0], route[-1]):
        draw.ellipse((x - 8, y - 8, x + 8, y + 8), fill="#675E4E")
    return pic


def render_frames(entry, detail=None):
    motion = Card(kind="photo", motion=entry["motion"]).motion
    clip = entry["clip"]
    intro = "bridge" if clip == "reaction" else "reaction"
    with av.open(str(FOOTAGE / (intro + ".mp4"))) as first:
        for frame in islice(first.decode(video=0), 30):
            yield frame.to_image()
    count = entry["frames"]
    if motion.kind == "parallax":
        with (
            Image.open(PACKAGE / "assets/silhouette.png") as mask,
            Image.open(PACKAGE / "assets/bridge_plate.webp") as plate,
        ):
            margin = motion.margin
            crop = (
                margin * SIZE[0],
                margin * SIZE[1],
                (1 - margin) * SIZE[0],
                (1 - margin) * SIZE[1],
            )
            for photo in islice(frames(clip), 30):
                yield photo.resize(SIZE, Image.Resampling.BICUBIC, box=crop)
            subject = photo.copy()
            subject.putalpha(mask)
            picture = DetailPicture(
                photo,
                motion,
                {motion.foreground: subject, motion.background: plate},
                STYLE,
                "ru",
            )
            if picture.fallback:
                raise ValueError("Invalid street parallax layers")
            for i in range(count + 30):
                yield picture.render(min(i / (count - 1), 1)).resize(
                    SIZE, Image.Resampling.LANCZOS
                )
        return
    if motion.kind == "trace":
        route = DetailPicture(street_map(motion.points), motion, {}, STYLE, "ru")
        panel_mask = Image.new("L", (440, 200))
        ImageDraw.Draw(panel_mask).rounded_rectangle(
            (0, 0, 439, 199), radius=15, fill=255
        )
    for i, frame in enumerate(islice(frames(clip), count + 30)):
        progress = min(i / (count - 1), 1)
        if motion.kind == "trace":
            panel = route.render(progress).resize(
                panel_mask.size, Image.Resampling.LANCZOS
            )
            frame.paste(panel, (50, 690), panel_mask)
            yield frame
            continue
        current = motion
        assets = {}
        if motion.kind == "highlight":
            # Eye-line displacement measured on frames 0, 13, 26, 39 of reaction.mp4.
            shift = (0, -0.024, -0.032, -0.04)
            j = min(i // 13, 2)
            dy = shift[j] + (shift[j + 1] - shift[j]) * (i - 13 * j) / 13
            r = motion.region
            current = motion.model_copy(
                update={
                    "region": r.model_copy(
                        update={"top": r.top + dy, "bottom": r.bottom + dy}
                    )
                }
            )
        elif motion.kind == "compare":
            second = frame.copy()
            l, t, r, b = (round(v) for v in pixels(motion.region, frame.size))
            tile = (
                ImageOps.fit(detail.convert("RGBA"), (r - l, b - t))
                if detail is not None
                else Image.new("RGBA", (r - l, b - t), "black")
            )
            second.alpha_composite(tile, (l, t))
            assets[motion.second_asset] = second
        picture = DetailPicture(frame, current, assets, STYLE, "ru")
        yield picture.render(progress).resize(SIZE, Image.Resampling.LANCZOS)


def render(
    slug: str,
    output: Path,
    poster: Path | None = None,
    detail: Image.Image | None = None,
):
    entry = next(e for e in catalog() if e["slug"] == slug)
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
        "540x960",
        "-r",
        "30",
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-metadata",
        "comment=Tears of Steel, Blender Foundation (CC BY 3.0), cropped and edited",
        str(output),
    ]
    result = (60 if entry["motion"]["kind"] == "parallax" else 30) + entry["frames"] - 1
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        for i, frame in enumerate(render_frames(entry, detail)):
            image = frame.convert("RGB")
            if poster and i == result:
                image.save(poster, quality=88)
            encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError(f"Encoding failed for {slug}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug", choices=[e["slug"] for e in catalog()])
    parser.add_argument("output", type=Path)
    parser.add_argument("--poster", type=Path)
    parser.add_argument(
        "--detail", type=Path, help="Replacement artwork for registered_reveal"
    )
    args = parser.parse_args()
    if args.detail:
        with Image.open(args.detail) as artwork:
            render(args.slug, args.output, args.poster, artwork.convert("RGBA"))
    else:
        render(args.slug, args.output, args.poster)
