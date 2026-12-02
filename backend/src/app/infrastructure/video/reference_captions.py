from app.application.videos.production import Subtitle
from app.domain.video import FACTS_STYLE
from app.infrastructure.starter_prompts.templates import load_catalog

# Coordinates and type sizes refer to the final portrait frame.


def timestamp(ms: int) -> str:
    centis = (ms + 5) // 10
    return f"{centis // 360000}:{centis // 6000 % 60:02}:{centis // 100 % 60:02}.{centis % 100:02}"


def reference_captions(subtitles: list[Subtitle], style: str) -> str:
    factual = style == FACTS_STYLE
    color = "&H54F2DB&" if factual else "&H63DFFF&"
    header = load_catalog().read("runtime/reference.ass").decode()
    output = [header.format(size=47 if factual else 42, margin=208 if factual else 352)]
    for sub in subtitles:
        text = sub.text
        # Caption text already excludes ASS control characters in the input schema.
        # Only highlight a literal substring of the approved caption.
        if sub.emphasis and sub.emphasis.strip() and sub.emphasis in text:
            start, emphasis, end = text.partition(sub.emphasis)
            accent = r"{\1c" + color + r"\fnDejaVu Serif\i1}"
            text = start + accent + emphasis + r"{\rCaption}" + end
        output.append(
            f"Dialogue: 0,{timestamp(sub.start_ms)},{timestamp(sub.end_ms)},Caption,,0,0,0,,{text}"
        )
    return "\n".join(output) + "\n"
