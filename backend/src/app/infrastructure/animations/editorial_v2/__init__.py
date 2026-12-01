"""Frozen edition of the published animation sources and their frame timings."""

import json
from inspect import getsource
from pathlib import Path

from app.application.videos.animation_types import AnimationSource

from . import charts, instruments, paper
from .drawing import disc, fitted, out, phase, polar, smooth, text_at

# Keep each exported project document self-contained and limited to its own artwork.
ARTWORK = {
    "calendar": (phase, smooth, out, disc, fitted, text_at, paper.calendar),
    "money": (phase, smooth, out, fitted, paper.money),
    "age": (phase, smooth, out, fitted, text_at, paper.age),
    "statement": (phase, out, fitted, text_at, paper.statement),
    "share": (phase, smooth, out, fitted, text_at, charts.share),
    "paths": (phase, smooth, disc, fitted, text_at, charts.paths),
    "bars": (phase, smooth, fitted, text_at, charts.bars),
    "grid": (phase, smooth, fitted, text_at, charts.grid),
    "ring": (smooth, polar, disc, fitted, text_at, instruments.ring),
    "dial": (phase, smooth, polar, disc, fitted, text_at, instruments.dial),
    "milestones": (phase, out, disc, fitted, text_at, instruments.milestones),
    "rate": (phase, smooth, out, fitted, text_at, instruments.rate),
}


def preset_source(kind: str) -> AnimationSource:
    config = json.loads(Path(__file__).with_name("config.json").read_text())[kind]
    parts = [getsource(fn).rstrip() for fn in ARTWORK[kind]]
    parts.append(
        "def draw_frame(image, frame, frames, result_frame, params):\n"
        "    t = min(1.0, frame / result_frame) if result_frame else 1.0\n"
        f"    {kind}(image, t, params)"
    )
    return AnimationSource(code="\n\n\n".join(parts) + "\n", config=config)
