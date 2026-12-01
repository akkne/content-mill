# 0085. Видео в чёрной рамке в каталоге эффектов

В «Монтаж → Эффекты» публикуем отдельную карточку для существующего окна из выпуска «В фокусе». Запись с типом effect в editing_catalog хранит версию, названия RU/EN, поля для раскадровки, Python и MP4. Код из карточки и монтажный компоновщик используют [одну функцию Pillow](../../backend/src/app/infrastructure/editing/effects/black_window_v1.py).

В [превью](../../backend/src/app/infrastructure/editing/effects/black_window_v1.mp4) показаны все 40 кадров [крупного плана женщины](../../backend/src/app/infrastructure/editing/transitions/v3/footage/reaction.mp4) из первых пяти склеек. В режиме detail кадр заполняет окно 948×754 на холсте 1080×1920. Код меняет переданный холст вызовом `place_in_window(canvas, picture, framing="detail")`. Готовый кадр уменьшается до 540×960 для каталога.

Для пересборки из корня репозитория в Python-окружении проекта выполните:

```sh
python -m app.infrastructure.editing.effects.preview frontend/public/effects/black_window-v1.webp
```

Видео адаптировано из Tears of Steel, © Blender Foundation. [Авторы](https://mango.blender.org/about/) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
