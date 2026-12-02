"""Look up the selected guide for orders using the older OpenMotion format."""

import json

from app.editing_resources import editing_direction
from app.infrastructure.starter_prompts.templates import load_catalog


def motion_guide(group, identifier):
    if not identifier:
        return None
    rows = json.loads(load_catalog().read(f"legacy/{group}.json"))
    return next((row for row in rows if row["id"] == identifier), None)


def montage_direction(settings):
    return editing_direction(
        settings,
        style=motion_guide("styles", settings.get("motion_template")),
        reel=motion_guide("reels", settings.get("reel_format")),
        outro=motion_guide("styles", settings.get("outro_template")),
    )
