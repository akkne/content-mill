"""Build the 9:16 gallery examples from moving footage, at native edit speed."""

import argparse
import json
import subprocess
from pathlib import Path

import av

from app.application.videos.reference_plan import Transition
from app.infrastructure.editing.transitions import compose

FPS = 30


def frames(path):
    with av.open(str(path)) as clip:
        for frame in clip.decode(video=0):
            yield frame.to_image().convert("RGB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--posters", type=Path, help="Write gallery WebP covers here")
    posters = parser.parse_args().posters
    if posters:
        posters.mkdir(parents=True, exist_ok=True)
    release = Path(__file__).parent / "v3"
    for entry in json.loads((release / "catalog.json").read_text()):
        slug = entry["slug"]
        transition = Transition(kind=slug, version=3, frames=entry["frames"])
        target = release / (slug + ".mp4")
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
            str(FPS),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-metadata",
            "comment=Tears of Steel (CC) Blender Foundation | mango.blender.org | CC BY 3.0; cropped and edited",
            "-movflags",
            "+faststart",
            str(target),
        ]
        first = frames(release / "footage/bridge.mp4")
        second = frames(release / "footage/reaction.mp4")
        with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
            for _ in range(FPS):
                encoder.stdin.write(next(first).tobytes())
            for frame in range(transition.frames):
                image = compose(next(first), next(second), transition, frame)
                encoder.stdin.write(image.tobytes())
                if posters and frame == transition.frames // 2:
                    image.save(posters / f"{slug}-v3.webp", quality=88)
            for _ in range(FPS):
                encoder.stdin.write(next(second).tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError(f"Could not encode {target}")
        first.close()
        second.close()


if __name__ == "__main__":
    main()
