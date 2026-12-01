from dataclasses import dataclass
from importlib.resources import files
from mimetypes import guess_type

from app.domain.knowledge import ExampleEntry
from app.infrastructure.editing.subtitle_fonts import font_entries
from app.infrastructure.starter_prompts import MICHELIN


@dataclass(frozen=True)
class MontageTemplate:
    slug: str
    title: str
    english_title: str
    description: str
    english_description: str
    preview: str
    catalog: tuple[tuple[str, str, str], ...]

    samples: tuple[tuple[str, str, str], ...] = ()

    font_entries = staticmethod(font_entries)

    @staticmethod
    def reference_entries(kind):
        if kind == "animation":
            return []
        editing = files("app.infrastructure.editing")
        sources = [editing.joinpath("street_v2", "catalog.json")]
        sources.extend(editing.joinpath("transitions", "v3", "footage").iterdir())
        sources.extend(editing.joinpath("street_v2", "assets").iterdir())
        if kind == "transition":
            sources.append(editing.joinpath("transitions", "v3", "lamppost.png"))
        entries = []
        for source in sources:
            if source.name.startswith(".") or not source.is_file():
                continue
            mime = guess_type(source.name)[0]
            category = mime.split("/")[0] if mime else "file"
            document = source.name.endswith(".json")
            entries.append(
                ExampleEntry(
                    source.name,
                    None,
                    source.name,
                    "document" if document else category,
                    source.read_bytes(),
                    "plain" if document else mime,
                )
            )
        return entries

    def sample_entries(self):
        for title, _, filename in self.samples:
            yield ExampleEntry(
                filename,
                None,
                title + ".mp4",
                "video",
                files(__package__)
                .joinpath(self.slug + "-samples", filename)
                .read_bytes(),
                "video/mp4",
            )

    def preview_path(self):
        return files(__package__).joinpath(self.preview)

    def documents(self):
        root = files(__package__)
        return tuple(
            ExampleEntry(
                filename,
                stage,
                name,
                "document",
                root.joinpath(filename).read_bytes(),
                "markdown",
            )
            for stage, name, filename in self.catalog
        )

    def original(self, entry):
        path = files(__package__).joinpath(self.slug + "-original", entry.id)
        return path.read_bytes() if path.is_file() else None


FOCUS_OVERLAYS = {
    "05-scenes.md": "focus-scenes.md",
    "06-assets.md": "focus-assets.md",
    "07-motion.md": "focus-motion.md",
    "08-edit.md": "focus-edit.md",
    "09-review.md": "focus-review.md",
}


TEMPLATES = {
    template.slug: template
    for template in (
        MontageTemplate(
            "michelin",
            "Братья Мишлен",
            "Michelin brothers",
            "25 секунд о том, как появился гид Мишлен. Четыре выхода ведущего чередуются с фотографиями, раскрытием деталей и перелистыванием календаря.",
            "A 25-second history of the Michelin Guide. Four presenter appearances alternate with photos, masked reveals and a flipping calendar.",
            "michelin.mp4",
            MICHELIN,
        ),
        MontageTemplate(
            "focus",
            "Быстрый монтаж рилса с вставкой фото",
            "Fast reel edit with photo inserts",
            "Четыре выхода ИИ-ведущего, документальные фото и короткая графика в ритме «Братьев Мишлен». Камера ведёт взгляд к детали на слове ведущего.",
            "Four AI presenter appearances, documentary photos and brief graphics follow the Michelin brothers edit. The camera lands on each detail as the presenter names it.",
            "focus.mp4",
            tuple(
                (stage, name, FOCUS_OVERLAYS.get(filename, filename))
                for stage, name, filename in MICHELIN
            ),
            (
                ("Приближение к детали", "Fast push-in", "zoom.mp4"),
                ("Медленный наезд", "Slow push-in", "zoom-slow.mp4"),
                ("Счётчик года", "Year counter", "year.mp4"),
                ("Подсветка фрагмента", "Selective focus", "highlight.mp4"),
                ("Прорисовка маршрута", "Route trace", "trace.mp4"),
                ("Сравнение состояний", "Registered reveal", "compare.mp4"),
                ("Параллакс фотографии", "Photo parallax", "parallax.mp4"),
            ),
        ),
    )
}
