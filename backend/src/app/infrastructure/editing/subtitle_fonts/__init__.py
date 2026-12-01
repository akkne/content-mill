from pathlib import Path

from app.domain.knowledge import ExampleEntry
from app.domain.subtitles import PRESETS, REFERENCE_ITALIC

ROOT = Path(__file__).parent
REFERENCE = ROOT.parents[1] / "video" / "reference_fonts"


def font_path(name):
    return (
        REFERENCE if name in {PRESETS["michelin"]["font"], REFERENCE_ITALIC} else ROOT
    ) / name


def font_entries(required):
    for name in sorted(required - {"licenses.txt"}):
        yield ExampleEntry(
            name, None, name, "file", font_path(name).read_bytes(), "font/ttf"
        )
    if "licenses.txt" not in required:
        return
    yield ExampleEntry(
        "licenses",
        None,
        "licenses.txt",
        "file",
        (ROOT / "licenses.txt").read_bytes(),
        "text/plain",
    )
