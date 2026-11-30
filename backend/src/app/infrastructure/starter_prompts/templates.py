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

    samples: tuple[tuple[str, str], ...] = ()

    def sample_entries(self):
        for title, filename in self.samples:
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
            "В фокусе",
            "In Focus",
            "История через деталь. На примере печатной афиши камера находит улику на полях и показывает исправленный оттиск на слове рассказчика.",
            "A story told through a detail. Find the registration marks on a poster proof and see the corrected print on the narrator’s cue.",
            "focus.mp4",
            (
                ("Монтаж и субтитры", "Рабочая папка v2.md", "00-v2-workspace.md"),
                ("Аватар", "Образ персонажа и одежда.md", "10-character-look.md"),
                ("Раскадровка", "Персонажи и сцены.md", "focus-scenes.md"),
                ("Медиаматериалы", "Подбор кадров.md", "focus-assets.md"),
                ("Анимации", "Задание на движение.md", "focus-motion.md"),
                ("Монтаж и субтитры", "Монтажный лист.md", "focus-edit.md"),
                ("Рендер и проверка", "Проверка рендера.md", "focus-review.md"),
                ("Рендер и проверка", "Сохранение и ссылка.md", "11-v2-delivery.md"),
            ),
            (
                ("Приближение к детали", "zoom.mp4"),
                ("Подсветка фрагмента", "highlight.mp4"),
                ("Прорисовка маршрута", "trace.mp4"),
                ("Сравнение состояний", "compare.mp4"),
                ("Параллакс фотографии", "parallax.mp4"),
            ),
        ),
    )
}
