import json

from app.domain.knowledge import ExampleEntry
from app.infrastructure.starter_prompts.templates import load_catalog


def example_entries() -> list[ExampleEntry]:
    formats = {"video": "video/mp4", "audio": "audio/mp4", "image": "image/png"}
    catalog = load_catalog()
    entries = []
    for item in json.loads(catalog.read("examples/tree.json")):
        kind = item["type"]
        name = item["name"] if item["parent"] else "Пример проекта"
        content, fmt = b"", ""
        if kind == "file":
            kind = "document"
            content = (
                catalog.read(item["catalog_path"])
                if "catalog_path" in item
                else item["content"].encode()
            )
            fmt = "markdown" if name.endswith(".md") else "plain"
        elif kind in formats:
            content = catalog.read(item["catalog_path"])
            fmt = formats[kind]
        entries.append(
            ExampleEntry(item["id"], item["parent"], name, kind, content, fmt)
        )
    return entries
