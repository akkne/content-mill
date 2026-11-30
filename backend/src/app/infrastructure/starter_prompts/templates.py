from dataclasses import dataclass
from importlib.resources import files

from app.domain.knowledge import ExampleEntry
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
    )
}
