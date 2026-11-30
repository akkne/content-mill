"""Build the five catalog previews from replaceable photographs at 30 fps."""

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageOps

from app.application.videos.reference_plan import Transition
from app.infrastructure.editing.transitions import compose


def main():
    folder = Path(__file__).parent
    photos = []
    for filename in ("rocket.jpg", "hubble.jpg"):
        with Image.open(folder / filename) as source:
            canvas = Image.new("RGB", (360, 640), "#111315")
            picture = ImageOps.fit(
                source.convert("RGB"), (324, 400), centering=(0.53, 0.5)
            )
            canvas.paste(picture, (18, 120))
            photos.append(canvas)
    for entry in json.loads((folder / "catalog.json").read_text()):
        transition = Transition(kind=entry["slug"], frames=entry["frames"])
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
            "360x640",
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
            str(folder / (transition.kind + ".mp4")),
        ]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as process:
            for i in range(22 + transition.frames + 30):
                local = max(0, i - 22)
                process.stdin.write(compose(*photos, transition, local).tobytes())
            process.stdin.close()
            if process.wait():
                raise RuntimeError(f"Could not render {transition.kind}")


if __name__ == "__main__":
    main()
