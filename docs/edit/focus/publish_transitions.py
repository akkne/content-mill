"""Rebuild the Focus entries of the Transitions gallery from the accepted release."""

import argparse
import json
import subprocess
from copy import deepcopy
from pathlib import Path

import av
from PIL import Image

from app.application.videos.storyboard import DirectedScene
from app.infrastructure.editing.transitions.focus.photo_frame import prepare_frame
from app.infrastructure.video.reference_render import WINDOW_BOX

REPO = Path(__file__).resolve().parents[3]
PACKAGE = REPO / "backend/src/app/infrastructure/editing/transitions/focus"
POSTERS = REPO / "frontend/public/transitions"

# Slug, shot number, displayed names and what to look for on the cue.
PRESETS = [
    (
        "push_fast",
        5,
        "Быстрый наезд",
        "Fast push-in",
        "Камера за восемь кадров входит в строку Chambly и останавливается на слове «адреса».",
        "The camera punches into the Chambly entry in eight frames and settles on the spoken word “addresses”.",
    ),
    (
        "push_slow",
        2,
        "Медленный наезд",
        "Slow push-in",
        "За 2,67 секунды камера приближается к надписи на красной обложке и даёт время её прочитать.",
        "A 2.67-second push brings the inscription on the red cover close enough to read.",
    ),
    (
        "focus_dim",
        8,
        "Подсветка фрагмента",
        "Selective focus",
        "Верхняя дуга шины остаётся резкой, а бумага вокруг неё мягко темнеет.",
        "The top arc of the tyre stays sharp while the surrounding paper gently darkens.",
    ),
    (
        "focus_marker",
        2,
        "Подсветка маркером",
        "Marker highlight",
        "Полупрозрачный маркер проходит слева направо по надписи на обложке.",
        "A translucent marker sweeps across the cover inscription from left to right.",
    ),
    (
        "focus_outline",
        2,
        "Подсветка контуром",
        "Outline highlight",
        "Тонкий скруглённый контур проявляется вокруг надписи на слове «книжку».",
        "A rounded outline appears around the inscription as the presenter says “book”.",
    ),
    (
        "route_trace",
        7,
        "Прорисовка маршрута",
        "Route trace",
        "Бордовая линия следует изгибам дороги на старом плане Ангулема.",
        "A burgundy line traces the bends of a road on the historical map of Angoulême.",
    ),
    (
        "registered_reveal",
        10,
        "Проявление детали",
        "Registered reveal",
        "Под сканом страницы появляется звезда. Год и бумага стоят на месте.",
        "A star appears below the scanned page while the year and paper stay in place.",
    ),
    (
        "book_parallax",
        11,
        "Параллакс фотографии",
        "Photo parallax",
        "Красная книга и бумажный фон смещаются с разной скоростью на фамилии «Мишлен».",
        "The red book shifts against the paper background as the presenter says “Michelin”.",
    ),
    (
        "year_counter",
        9,
        "Счётчик года",
        "Year counter",
        "Два разряда прокручиваются от 1900 к 1926 и останавливаются на слове «шестом».",
        "Two digit wheels advance from 1900 to 1926 and stop on the spoken year.",
    ),
]


def scene_call(scene):
    call = {
        k: scene[k]
        for k in ("start_word", "offset_frames", "result_word", "direction", "source")
    }
    visual = scene["visual"]
    call["visual"] = {
        k: deepcopy(visual[k])
        for k in (
            "kind",
            "asset",
            "intent",
            "motion",
            "motion_start",
            "references",
            "photo_window",
            "header",
            "first",
            "last",
        )
        if k in visual
    }
    return call


def encode(folder, entry, first, end, result, variant, scene):
    # Include the 30 original master frames on each side and keep the speech clock.
    call = entry["storyboard_call"]
    target = PACKAGE / (entry["slug"] + ".mp4")
    movie = folder / "final.mp4"
    audio = ["-ss", f"{first / 30:.9f}", "-i", str(movie)]
    codec = [
        "-t",
        f"{(end - first) / 30:.9f}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(target),
    ]
    command = ["ffmpeg", "-v", "error", "-y"]
    if variant:
        draw_frame = prepare_frame(folder, call["visual"])
        raw = [
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "540x960",
            "-r",
            "30",
            "-i",
            "-",
        ]
        with (
            subprocess.Popen(
                command + raw + audio + ["-map", "0:v", "-map", "1:a"] + codec,
                stdin=subprocess.PIPE,
            ) as encoder,
            av.open(str(movie)) as src,
        ):
            start = scene["start_frame"] + call["visual"]["motion_start"]
            for i, sample in enumerate(src.decode(video=0)):
                if i < first:
                    continue
                if i >= end:
                    break
                frame = sample.to_image()
                if i < scene["end_frame"]:
                    progress = min(1, max(0, (i - start) / (result - start)))
                    frame.paste(draw_frame(progress).crop(WINDOW_BOX), WINDOW_BOX)
                encoder.stdin.write(
                    frame.resize((540, 960), Image.Resampling.LANCZOS).tobytes()
                )
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError(f"Encoding failed for {target.name}")
    else:
        subprocess.run(
            command
            + audio
            + ["-map", "0:v", "-map", "0:a", "-vf", "scale=540:960:flags=lanczos"]
            + codec,
            check=True,
        )
    subprocess.run(
        command
        + [
            "-i",
            str(target),
            "-vf",
            f"select=eq(n\\,{result - first})",
            "-frames:v",
            "1",
            str(POSTERS / (entry["slug"] + "-v1.webp")),
        ],
        check=True,
    )


def publish(folder):
    plan = json.loads((folder / "edit-plan.json").read_text())
    entries = []
    for slug, number, name, english, desc, en_desc in PRESETS:
        scene = plan["scenes"][number - 1]
        call = scene_call(scene)
        variant = slug in {"focus_marker", "focus_outline"}
        visual = call["visual"]
        if variant:
            zoom = visual["motion"]
            mode = slug.removeprefix("focus_")
            visual.update(
                intent="highlight",
                motion_start=scene["result_frame"] - scene["start_frame"] - 8,
                motion=dict(
                    kind="highlight",
                    mode=mode,
                    crop=zoom["end_crop"],
                    region=zoom["region"],
                ),
            )
            call["direction"] = desc
        DirectedScene.model_validate(call)
        start = scene["start_frame"] + visual.get("motion_start", 0)
        result = scene["result_frame"]
        entry = dict(
            slug=slug,
            name=name,
            english=english,
            description=desc,
            english_description=en_desc,
            frames=result - start + 1,
            storyboard_call=call,
            poster=f"/transitions/{slug}-v1.webp",
        )
        encode(folder, entry, start - 30, result + 31, result, variant, scene)
        entries.append(entry)
    group = next(c for c in plan["captions"] if c.get("accent_word") == 6)
    start = (plan["words"][6]["start_ms"] * 30 + 999) // 1000
    accent = {
        "slug": "caption_accent",
        "name": "Подсветка слова в субтитрах",
        "english": "Spoken word highlight",
        "description": "На слове «бесплатно» меняется цвет титра. За три кадра слово поднимается на строку.",
        "english_description": "The word “free” appears in the accent colour and rises to the baseline over three frames.",
        "frames": 4,
        "storyboard_call": {"captions": [group]},
        "poster": "/transitions/caption_accent-v1.webp",
    }
    encode(folder, accent, start - 30, start + 34, start + 3, False, None)
    entries.append(accent)
    (PACKAGE / "catalog.json").write_text(
        json.dumps(entries, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    publish(parser.parse_args().folder)
