"""Extract the full preview and seven sound-on scene examples from the approved master."""

import argparse
import json
import subprocess
from pathlib import Path

SAMPLES = {
    2: "zoom-slow",
    5: "zoom",
    7: "trace",
    8: "highlight",
    9: "year",
    10: "compare",
    11: "parallax",
}


def publish(folder, output):
    board = json.loads((folder / "storyboard.json").read_text())
    fps = board["fps"]
    output.mkdir(exist_ok=True, parents=True)
    samples = output / "focus-samples"
    samples.mkdir(exist_ok=True)

    def encode(target, first, end):
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(folder / "final.mp4"),
                "-vf",
                f"trim=start_frame={first}:end_frame={end},setpts=PTS-STARTPTS,scale=540:960:flags=lanczos",
                "-af",
                f"atrim=start={first / fps:.9f}:end={end / fps:.9f},asetpts=PTS-STARTPTS",
                "-c:v",
                "libx264",
                "-crf",
                "19",
                "-preset",
                "medium",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(target),
            ],
            check=True,
        )

    encode(output / "focus.mp4", 0, board["duration_frames"])
    for scene in board["scenes"]:
        if slug := SAMPLES.get(scene["scene"]):
            encode(samples / (slug + ".mp4"), scene["start_frame"], scene["end_frame"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    publish(args.folder, args.output)
