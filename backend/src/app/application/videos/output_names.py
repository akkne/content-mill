import re
from collections.abc import Iterable
from datetime import datetime
from zoneinfo import ZoneInfo


def video_output_name(
    title: str, created_at: datetime, siblings: Iterable[str], extension: str = ""
) -> str:
    title = (
        " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title).split()).strip(". ")
        or "Ролик"
    )
    date = created_at.astimezone(ZoneInfo("Europe/Moscow")).strftime("%d%m%y")
    used = {name.casefold() for name in siblings}
    index = 1
    while True:
        suffix = f" {date}" + (f" ({index})" if index > 1 else "") + extension
        name = title[: 160 - len(suffix)].rstrip() + suffix
        if name.casefold() not in used:
            return name
        index += 1
