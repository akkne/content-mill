"""One published S3 catalog snapshot, shared by installation, preview and MCP."""

import json
from hashlib import sha256
from mimetypes import guess_type
from pathlib import PurePosixPath

from app.domain.knowledge import DocumentStorageError, ExampleEntry
from app.infrastructure.storage.s3_documents import S3DocumentStore

INDEX = "editing/catalog.json"
BLOBS = "editing/objects/"


class EditingCatalog:
    def __init__(self, store, index):
        self.store = store
        self.files = index["files"]
        self.definition = index["catalog"]

    def read(self, path):
        digest = self.files[path]
        body = self.store.get(BLOBS + digest)
        if sha256(body).hexdigest() != digest:
            raise DocumentStorageError(f"Не совпала контрольная сумма файла {path}")
        return body

    def document(self, row):
        return ExampleEntry(
            row["id"],
            row["parent"],
            row["name"],
            "document",
            self.read(row["path"]),
            "markdown",
        )

    def starter_prompts(self):
        return tuple(self.document(row) for row in self.definition["general"])

    def workflow(self):
        return "\n\n".join(
            self.read(path).decode().strip() for path in self.definition["workflow"]
        )

    def workflow_materials(self):
        return {
            p.removeprefix("materials/"): {
                "sha256": self.files[p],
                "url": self.store.download_url(BLOBS + self.files[p]),
            }
            for p in self.definition.get("shared_materials", ())
        }

    def template(self, slug):
        return MontageTemplate(self, self.definition["styles"][slug])

    def preset_paths(self, kind):
        prefix = f"presets/{kind}/"
        return sorted(
            p for p in self.files if p.startswith(prefix) and p.endswith(".json")
        )

    def preset(self, kind, slug):
        return json.loads(self.read(f"presets/{kind}/{slug}.json"))

    def presets(self, kind):
        return [json.loads(self.read(path)) for path in self.preset_paths(kind)]

    def preview(self, kind, slug):
        path = f"presets/{kind}/{slug}.mp4"
        return self.read(path) if path in self.files else None

    def entry(self, path):
        name = PurePosixPath(path).name
        ext = PurePosixPath(path).suffix
        mime = guess_type(name)[0] or "application/octet-stream"
        if ext in {".md", ".json", ".py", ".txt"}:
            kind, fmt = "document", "markdown" if ext == ".md" else "plain"
        else:
            category = mime.split("/")[0]
            kind, fmt = (
                category if category in {"video", "image", "audio"} else "file",
                mime,
            )
        return ExampleEntry(path, None, name, kind, self.read(path), fmt)

    def font_entries(self, required):
        for name in sorted(required):
            fmt = "text/plain" if name == "licenses.txt" else "font/ttf"
            yield ExampleEntry(
                name, None, name, "file", self.read("fonts/" + name), fmt
            )


def load_catalog():
    store = S3DocumentStore()
    return EditingCatalog(store, json.loads(store.get(INDEX)))


class MontageTemplate:
    def __init__(self, catalog, style):
        self.catalog = catalog
        self.style = style
        self.slug = style["slug"]
        self.title = style["title"]
        self.english_title = style["english_title"]
        self.description = style["description"]
        self.english_description = style["english_description"]
        self.samples = style["samples"]
        self.font_entries = catalog.font_entries

    def documents(self):
        return tuple(
            self.catalog.document(row)
            for row in [
                *self.catalog.definition.get("shared_documents", ()),
                *self.style["documents"],
            ]
        )

    def original(self, entry):
        path = self.style["originals"].get(entry.id)
        return self.catalog.read(path) if path else None

    def editing_presets(self, kind):
        for row in self.catalog.presets(kind):
            yield row["slug"], row, self.catalog.preview(kind, row["slug"])

    def reference_entries(self, kind):
        return [
            self.catalog.entry(path)
            for path in self.catalog.definition["references"][kind]
        ]

    def material_paths(self):
        return [
            *self.catalog.definition.get("shared_materials", ()),
            *self.style["materials"],
        ]

    def material_entry(self, path):
        return self.catalog.entry(path)

    def sample_entries(self):
        for title, _, path in self.samples:
            yield ExampleEntry(
                path,
                None,
                title + ".mp4",
                "video",
                self.catalog.read(path),
                "video/mp4",
            )

    def preview(self, path=None):
        return self.catalog.read(path or self.style["preview"])
