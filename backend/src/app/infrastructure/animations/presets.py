from inspect import getsource

from app.application.videos.animation_types import AnimationParams, AnimationSource
from app.infrastructure.animations import shapes
from app.infrastructure.video import reference_graphics as graphics

# Copy the original Python geometry into the editable document for each template.
SPECS = {
    "calendar": (
        "Перелистной календарь",
        "Flip calendar",
        "Дни перелистываются до указанной даты.",
        {"first": 1, "last": 27, "header": "НОЯБРЬ"},
        ["calendar_page", "calendar"],
        0.77,
    ),
    "share": (
        "Сектор доли",
        "Share of a whole",
        "Сектор отделяется от круга и показывает процент.",
        {"percent": 27},
        ["share"],
        0.51,
    ),
    "money": (
        "Денежный счётчик",
        "Money counter",
        "Сумма растёт до конечного значения.",
        {"first": 800, "last": 400000, "prefix": "₽"},
        ["money"],
        0.79,
    ),
    "paths": (
        "Две траектории",
        "Two trajectories",
        "Две линии последовательно показывают ряды данных.",
        {
            "path1": [0.05, 0.3, 0.8, 0.2],
            "path2": [0.1, 0.25, 0.6, 0.9],
            "unit": "Доля",
            "period": "за год",
        },
        ["points_at", "paths"],
        1,
    ),
    "age": (
        "Счётчик возраста",
        "Age counter",
        "Возраст меняется с правильной формой единицы.",
        {"first": 0, "last": 50, "units": ["год", "года", "лет"]},
        ["age"],
        0.5,
    ),
    "rate": (
        "Пересчёт темпа",
        "Rate projection",
        "Наблюдение за часть часа переводится в часовой темп.",
        {"samples": 5, "minutes": 10, "hours": 10, "phase": "hour", "language": "ru"},
        ["rate"],
        1,
    ),
    "statement": (
        "Акцент на выводе",
        "Statement card",
        "Крупная мысль с уточнением.",
        {"title": "ИТОГ", "detail": "За один день"},
        [],
        1,
    ),
}


EXTRA = {
    "ring": (
        "Кольцо прогресса",
        "Progress ring",
        "Доля или процент выполнения в кольце.",
        {"percent": 75},
    ),
    "bars": (
        "Сравнение величин",
        "Comparison bars",
        "До пяти величин на общей шкале.",
        {"values": [27, 50, 80], "labels": ["A", "B", "C"]},
    ),
    "milestones": (
        "Этапы процесса",
        "Milestones",
        "Линия соединяет этапы по порядку.",
        {"labels": ["Старт", "Проверка", "Итог"]},
    ),
    "grid": (
        "Сетка количества",
        "Unit grid",
        "Подсветка части группы в сетке.",
        {"total": 60, "count": 27},
    ),
    "dial": (
        "Шкала показателя",
        "Indicator dial",
        "Стрелка останавливается на целевом проценте.",
        {"percent": 65},
    ),
}
SPECS.update({key: (*value, [], 1) for key, value in EXTRA.items()})


def preset_source(kind):
    _, _, description, params, functions, end = SPECS[kind]
    if kind in EXTRA:
        code = getsource(getattr(shapes, kind)).replace(
            f"def {kind}(", "def draw_frame(", 1
        )
        return AnimationSource(
            code=code,
            config=AnimationParams(
                description=description,
                category="insert" if kind == "milestones" else "chart",
                params={**params, "accent": "#E5FF51"},
            ),
        )
    parts = ['PAPER, INK, RED, GRID = "#F5F4EE", "#151718", "#DB3349", "#494B50"']
    for name in ["unit", "ease_out", "label", *functions]:
        body = getsource(getattr(graphics, name))
        if name == "age":
            body = body.replace("    im.paste(age_background())\n", "").replace(
                "320, INK", '320, s["accent"]'
            )
        parts.append(body.rstrip())
    lines = [
        "def draw_frame(image, frame, frames, result_frame, params):",
        "    draw = ImageDraw.Draw(image)",
        "    arrival = min(1, frame / result_frame) if result_frame else 1",
    ]
    if kind == "paths":
        lines += [
            "    t = 0.755 * arrival if frame < result_frame else 0.755 + 0.245 * (frame - result_frame) / max(1, frames - result_frame - 1)",
            "    paths(image, draw, t, params)",
        ]
    elif kind == "rate":
        lines.append('    rate(draw, arrival, params, params["language"])')
    elif kind == "statement":
        lines += [
            '    label(draw, (540, 705), params["title"], 170, params["accent"])',
            '    if params.get("detail"):',
            '        label(draw, (540, 940), params["detail"], 69, PAPER)',
        ]
    else:
        lines.append(f"    {kind}(image, draw, arrival * {end}, params)")
    parts.append("\n".join(lines))
    return AnimationSource(
        code="\n\n\n".join(parts) + "\n",
        config=AnimationParams(
            description=description,
            category="chart" if kind in {"paths", "share", "rate"} else "insert",
            params={**params, "accent": "#E5FF51"},
        ),
    )
