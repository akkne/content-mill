# В фокусе. Задание на движение

Шаблоны работают с проверенным оригиналом в photo/reveal. Для счётчиков и диаграмм остаётся библиотека анимаций; paths строит числовые ряды. Для линии на карте используй trace. Типографику и фактуру исходника сохрани в карточке, общие accent, background, line_width, amplitude и easing укажи в detail_style. Толщина задаётся в пикселях основной композиции 1080×1920, амплитуда — в долях стороны оригинала. Характер движения — smooth, linear или ease_out. Для титров выбери caption_face=sans или serif_italic по типографике проекта.

Исполнитель берёт start_frame, end_frame, result_frame из таймлайна. motion_start — локальный кадр начала. В result_frame изображение достигает конечного состояния и удерживается до склейки. В каждом примере ниже visual относится к одной сцене. Вместо условных имён подставь закреплённые версии проекта. В серверном плане сначала передай intent и references, затем подбор кадров заполнит motion по оригиналам.

| Приём | Что проверяет исполнитель |
| --- | --- |
| zoom | Начальный и конечный кропы, вся region внутри конечного кадра. |
| highlight | region и режим marker, outline или dim. В dim участок остаётся резким. |
| trace | Точки в порядке рисования, reverse меняет направление, последняя видимая точка служит концом. Для условного маршрута включи illustrative. |
| compare | region, общий ориентир в координатах каждого исходника, second_scale относительно размера, приведённого к ширине первой версии. cut меняет кадр на самом слове, wipe заканчивается на слове. |
| parallax | Исходный снимок, прозрачный foreground и чистый background в единой системе координат. margin покрывает amplitude. Проверь край предмета в обеих крайних позициях. |

Опорное слово «полях», кадр 59 из 96.

```json
{"start_word": 0, "result_word": 1, "visual": {"kind": "photo", "asset": "proof", "intent": "zoom", "motion_start": 12, "motion": {"kind": "zoom", "start_crop": {"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 1.0}, "end_crop": {"left": 0.745, "top": 0.112, "right": 0.961, "bottom": 0.328}, "region": {"left": 0.805, "top": 0.198, "right": 0.902, "bottom": 0.243}}}}
```

Опорное слово «креста», кадр 59 из 96.

```json
{"start_word": 0, "result_word": 1, "visual": {"kind": "photo", "asset": "proof", "intent": "highlight", "motion_start": 12, "motion": {"crop": {"left": 0.745, "top": 0.112, "right": 0.961, "bottom": 0.328}, "region": {"left": 0.795, "top": 0.19202898550724637, "right": 0.91, "bottom": 0.25}, "kind": "highlight", "mode": "dim"}}}
```

Опорное слово «причала», кадр 59 из 96.

```json
{"start_word": 0, "result_word": 1, "visual": {"kind": "photo", "asset": "route", "intent": "trace", "motion_start": 12, "motion": {"kind": "trace", "crop": {"left": 0, "top": 0, "right": 1, "bottom": 1}, "points": [[0.15, 0.79], [0.38, 0.79], [0.38, 0.61], [0.56, 0.61], [0.73, 0.435]], "reverse": false, "line": "solid", "illustrative": true}}}
```

Опорное слово «метки», кадр 59 из 96.

```json
{"start_word": 0, "result_word": 1, "visual": {"kind": "photo", "asset": "proof", "intent": "compare", "motion_start": 12, "motion": {"crop": {"left": 0.745, "top": 0.112, "right": 0.961, "bottom": 0.328}, "region": {"left": 0.795, "top": 0.19202898550724637, "right": 0.91, "bottom": 0.25}, "kind": "compare", "second_asset": "print", "anchor": [0.83, 0.22028985507246376], "second_anchor": [0.83, 0.22028985507246376], "second_scale": 1.0, "transition": "wipe"}, "references": ["print"]}}
```

Опорное слово «Луна», кадр 59 из 96.

```json
{"start_word": 0, "result_word": 1, "visual": {"kind": "photo", "asset": "moon", "intent": "parallax", "motion_start": 12, "motion": {"kind": "parallax", "foreground": "moon-layer", "background": "sky", "direction": "right", "margin": 0.06}, "references": ["moon-layer", "sky"]}}
```
