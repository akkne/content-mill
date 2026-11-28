def visual_references(settings: dict) -> list[dict]:
    implicit = {
        f["version_id"]
        for character in settings.get("characters", [])
        for f in character["files"]
        if not f.get("selected", True)
    }
    return [
        source
        for source in settings.get("sources", [])
        if source["format"].startswith(("image/", "video/"))
        and source["id"] != settings.get("speaker_source_id")
        and source["id"] not in implicit
    ]


def reference_filename(version: str) -> str:
    return f"reference-{version}.json"
