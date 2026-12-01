"""Rebuild the black-window gallery clip and poster from the transition footage."""

import argparse
import subprocess
from pathlib import Path

import av
from PIL import Image

from app.infrastructure.editing.effects.black_window_v1 import place_in_window


def publish(poster: Path) -> None:
    folder = Path(__file__).parent
    footage = folder.parent / "transitions/v3/footage/reaction.mp4"
    with av.open(str(footage)) as clip:
        command = [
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
            "comment=Tears of Steel, Blender Foundation (CC BY 3.0), cropped and framed",
            str(folder / "black_window_v1.mp4"),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            canvas = Image.new("RGB", (1080, 1920))
            for index, frame in enumerate(clip.decode(video=0)):
                place_in_window(canvas, frame.to_image(), framing="detail")
                preview = canvas.resize((540, 960), Image.Resampling.LANCZOS)
                if index == 0:
                    preview.save(poster, quality=88)
                encoder.stdin.write(preview.tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Could not encode black window preview")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("poster", type=Path)
    publish(parser.parse_args().poster)
