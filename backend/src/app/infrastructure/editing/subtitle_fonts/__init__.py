from pathlib import Path

from app.domain.knowledge import ExampleEntry
from app.domain.subtitles import PRESETS, REFERENCE_ITALIC

ROOT = Path(__file__).parent
REFERENCE = ROOT.parents[1] / "video" / "reference_fonts"


def font_path(name):
    return (
        REFERENCE if name in {PRESETS["michelin"]["font"], REFERENCE_ITALIC} else ROOT
    ) / name


def font_entries():
    for name in [p["font"] for p in PRESETS.values()] + [REFERENCE_ITALIC]:
        yield ExampleEntry(
            name, None, name, "file", font_path(name).read_bytes(), "font/ttf"
        )
    yield ExampleEntry(
        "licenses",
        None,
        "licenses.txt",
        "file",
        (ROOT / "licenses.txt").read_bytes(),
        "text/plain",
    )
