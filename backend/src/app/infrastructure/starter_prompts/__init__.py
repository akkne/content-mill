from functools import lru_cache
from importlib.resources import files

from app.domain.knowledge import ExampleEntry

# Stage, project document name and packaged Markdown source.
GENERAL = (
    ("Бриф и источники", "Проверка фактов.md", "01-facts.md"),
    ("Сценарий и хуки", "Первый кадр и хук.md", "02-hook.md"),
    ("Сценарий и хуки", "Сценарий и реплики.md", "03-script.md"),
    ("Голос", "Подготовка речи.md", "04-speech.md"),
)

MICHELIN = (
    ("Монтаж и субтитры", "Рабочая папка v2.md", "00-v2-workspace.md"),
    ("Аватар", "Образ персонажа и одежда.md", "10-character-look.md"),
    ("Раскадровка", "Персонажи и сцены.md", "05-scenes.md"),
    ("Медиаматериалы", "Подбор кадров.md", "06-assets.md"),
    ("Анимации", "Задание на движение.md", "07-motion.md"),
    ("Монтаж и субтитры", "Монтажный лист.md", "08-edit.md"),
    ("Рендер и проверка", "Проверка рендера.md", "09-review.md"),
    ("Рендер и проверка", "Сохранение и ссылка.md", "11-v2-delivery.md"),
    ("Раскадровка", "Хронометраж примера.md", "12-michelin-timing.md"),
)


@lru_cache(maxsize=1)
def starter_prompts() -> tuple[ExampleEntry, ...]:
    root = files(__package__)
    return tuple(
        ExampleEntry(
            filename,
            f"Промпты/{stage}",
            name,
            "document",
            root.joinpath(filename).read_bytes(),
            "markdown",
        )
        for stage, name, filename in GENERAL
    )


def montage_workflow() -> str:
    stages = (
        "00-v2-workspace.md",
        "01-facts.md",
        "03-script.md",
        "04-speech.md",
        "05-scenes.md",
        "06-assets.md",
        "07-motion.md",
        "08-edit.md",
        "09-review.md",
        "11-v2-delivery.md",
    )
    root = files(__package__)
    return "\n\n".join(
        root.joinpath(name).read_text("utf-8").strip() for name in stages
    )
