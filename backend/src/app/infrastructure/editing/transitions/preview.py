"""Render the published motion presets on real photos at 30 fps."""

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageOps

from app.application.videos.reference_plan import Transition
from app.infrastructure.editing.transitions import compose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--posters", type=Path, help="Write gallery WebP covers here")
    posters = parser.parse_args().posters
    if posters:
        posters.mkdir(parents=True, exist_ok=True)
    folder = Path(__file__).parent
    size = (540, 960)
    photos = []
    for filename in ("rocket.jpg", "hubble.jpg"):
        with Image.open(folder / filename) as source:
            photos.append(ImageOps.fit(source.convert("RGB"), size))
    release = folder / "v2"
    for entry in json.loads((release / "catalog.json").read_text()):
        transition = Transition(kind=entry["slug"], version=2, frames=entry["frames"])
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
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(release / (transition.kind + ".mp4")),
        ]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as process:
            for first, second in (photos, photos[::-1]):
                for _ in range(15):
                    process.stdin.write(first.tobytes())
                for frame in range(transition.frames):
                    image = compose(first, second, transition, frame)
                    process.stdin.write(image.tobytes())
                    if (
                        posters
                        and first is photos[0]
                        and frame == transition.frames // 2
                    ):
                        image.save(posters / f"{transition.kind}-v2.webp", quality=88)
            process.stdin.close()
            if process.wait():
                raise RuntimeError(f"Could not render {transition.kind}")


if __name__ == "__main__":
    main()
