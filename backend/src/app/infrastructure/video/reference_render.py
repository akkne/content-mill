"""Deterministic 30 fps render from pinned images, presenter footage and master PCM."""

import argparse
import hashlib
import json
import math
import subprocess
import wave
from contextlib import ExitStack
from functools import lru_cache
from io import BytesIO
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

import av
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageOps

from app.application.videos.reference_plan import FPS, ReferencePlan, transition_handle
from app.infrastructure.editing.effects.black_window_v1 import (
    WINDOW_BOX,
    place_in_window,
)
from app.infrastructure.editing.transitions import compose as compose_transition
from app.infrastructure.video import reference_graphics as g
from app.infrastructure.video.asset_preview import check_size
from app.infrastructure.video.detail_motion import DetailPicture
from app.infrastructure.video.subtitle_layer import caption_y, styled_layer

SIZE = (1080, 1920)
FOCUS_CAPTION_Y = 1400


def wav_clock(path):
    with wave.open(str(path), "rb") as track:
        return track.getnframes(), track.getframerate()


def loudness(path):
    measured = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-i",
            str(path),
            "-vn",
            "-af",
            "loudnorm=I=-14.5:TP=-1.2:LRA=9:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        check=True,
        text=True,
    )
    return json.JSONDecoder().raw_decode(
        measured.stderr[measured.stderr.rindex("{") :]
    )[0]


def audio_filter(stats):
    mapping = {
        "measured_I": "input_i",
        "measured_TP": "input_tp",
        "measured_LRA": "input_lra",
        "measured_thresh": "input_thresh",
        "offset": "target_offset",
    }
    if not all(math.isfinite(float(stats[k])) for k in mapping.values()):
        raise ValueError(
            "The narration is silent or too short for loudness measurement"
        )
    return "loudnorm=I=-14.5:TP=-1.2:LRA=9:linear=true:" + ":".join(
        f"{k}={stats[v]}" for k, v in mapping.items()
    )


@lru_cache(maxsize=12)
def photo(path):
    with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as source:
        check_size(*source.size)
        pic = ImageOps.exif_transpose(source).convert("RGBA")
        pic.thumbnail((990, 1300), Image.Resampling.LANCZOS)
        return pic


def card_frame(canvas, pic, p, local, reveal, framing="whole"):
    if framing == "detail":
        dx, dy = pic.width // 9, pic.height // 9
        pic = pic.crop((dx, dy, pic.width - dx, pic.height - dy))
    factor = min(1, min(952 / pic.width, 1100 / pic.height)) * (0.96 + 0.04 * p)
    size = tuple(max(1, round(v * factor)) for v in pic.size)
    pic = pic.resize(size, Image.Resampling.LANCZOS)
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size[0] - 1, size[1] - 1), 30, fill="white"
    )
    if reveal:
        ImageDraw.Draw(mask).rectangle(
            (round(size[0] * g.ease_out(local)), 0, size[0], size[1]), fill=0
        )
    canvas.paste(
        pic,
        ((1080 - size[0]) // 2, 790 - size[1] // 2),
        ImageChops.multiply(mask, pic.getchannel("A")),
    )


def shot_picture(canvas, picture, framing, windowed=False):
    """Use the frame as the stage. Preserve the whole subject on a wide source."""
    if windowed:
        place_in_window(canvas, picture, framing)
        return
    if framing == "detail":
        picture = ImageOps.fit(picture, canvas.size, Image.Resampling.BICUBIC)
    else:
        picture = ImageOps.contain(picture, canvas.size, Image.Resampling.BICUBIC)
    canvas.paste(
        picture,
        ((canvas.width - picture.width) // 2, (canvas.height - picture.height) // 2),
        picture,
    )


def caption_image(plan, group, active, portrait, light, accent_rise=0, font_paths=None):
    style = getattr(plan, "detail_style", None)
    parts = []
    numbers = {n.first: n for n in plan.numbers if group.first <= n.first <= group.last}
    i = group.first
    while i <= group.last:
        number = numbers.get(i)
        last = number.last if number else i
        text = number.text if number else plan.words[i].text
        emph = group.accent_word is not None and i <= group.accent_word <= last
        parts.append(
            (
                text if getattr(plan, "subtitle_style", None) else text.upper(),
                emph,
                i <= active,
            )
        )
        i = last + 1
    if selected := getattr(plan, "subtitle_style", None):
        if light:
            selected = selected.model_copy(
                update={
                    field: "#000000"
                    for field in ("color", "accent")
                    if getattr(selected, field).upper() == "#FFFFFF"
                }
            )
        return styled_layer(parts, selected, font_paths, accent_rise)
    for size in range(69, 15, -2):
        rows = [[]]
        widths = [0]
        for word, accent, visible in parts:
            face = g.font(
                size,
                style.caption_face == "serif_italic"
                if style and style.caption_face != "project"
                else accent and plan.profile in {"numbers", "edit"},
            )
            w = math.ceil(face.getlength(word))
            space = round(size * 0.26)
            if rows[-1] and widths[-1] + space + w > 952:
                rows.append([])
                widths.append(0)
            widths[-1] += w + (space if rows[-1] else 0)
            rows[-1].append((word, accent, visible, face, w))
        if len(rows) <= 2 and max(widths) <= 952:
            break
    layer = Image.new("RGBA", (1080, 2 * (size + 20) + 12))
    draw = ImageDraw.Draw(layer)
    for row, (items, width) in enumerate(zip(rows, widths, strict=True)):
        x = (1080 - width) // 2
        for word, accent, visible, face, w in items:
            if visible:
                fill = (
                    ("#292821" if light else plan.accent)
                    if accent
                    else (g.INK if light else "#FFFFFF")
                )
                draw.text(
                    (x, 8 + row * (size + 14) + (accent_rise if accent else 0)),
                    word,
                    font=face,
                    fill=fill,
                    anchor="lt",
                    stroke_width=3
                    if portrait or getattr(plan, "template_version", 1) == 4
                    else 0,
                    stroke_fill="#f8f2e5"
                    if light and style and style.layout == "portrait"
                    else "#181818",
                )
            x += w + space
    return layer


def white_caption_band(frame, bounds, y, style):
    if not bounds or "#FFFFFF" not in (style.color.upper(), style.accent.upper()):
        return False
    x0, top, x1, bottom = bounds
    sample = frame.resize(
        (1, 1), Image.Resampling.BOX, (x0, y + top, x1, y + bottom)
    ).getpixel((0, 0))
    if style.background:
        opacity = style.background_opacity / 100
        backdrop = ImageColor.getrgb(style.background_color)
        sample = [a * (1 - opacity) + b * opacity for a, b in zip(sample, backdrop)]
    return min(sample) >= 220


def soundtrack_args(audio_stats, duration, music=None):
    narration = audio_filter(audio_stats) + f",atrim=duration={duration:.9f}"
    if not music or music[0]["volume"] == 0:
        return ["-map", "0:v", "-map", "1:a:0", "-af", narration]
    mix, path = music
    # Seek the music input only. The narration remains the master clock.
    return [
        "-ss",
        str(mix["start_ms"] / 1000),
        "-i",
        str(path),
        "-map",
        "0:v",
        "-filter_complex",
        (
            f"[1:a:0]{narration},aresample=48000[voice];"
            f"[2:a:0]atrim=duration={duration:.9f},loudnorm=I=-14.5:TP=-1.2:LRA=9,"
            f"aresample=48000,volume={mix['volume']}[bed];"
            "[voice][bed]amix=inputs=2:duration=first:normalize=0,"
            "alimiter=limit=0.87:level=0:latency=1[mixed]"
        ),
        "-map",
        "[mixed]",
    ]


def render_files(
    plan: ReferencePlan,
    audio: Path,
    images: dict,
    faces: dict,
    target: Path,
    *,
    draft=False,
    music=None,
):
    if wav_clock(audio) != (plan.samples, plan.sample_rate):
        raise ValueError("Master differs from plan clock")
    for scene in plan.scenes:
        visual = scene.visual
        if (
            visual.kind in {"photo", "reveal"}
            and visual.sha256
            and hashlib.sha256(images[visual.asset].read_bytes()).hexdigest()
            != visual.sha256
        ):
            raise ValueError("Photograph differs from approved source")
    width = 360 if draft else 1080
    fast_edit = plan.template_version == 4
    font_paths = (
        {name: images["subtitle/" + name] for name in plan.subtitle_style.font_names()}
        if plan.subtitle_style
        else None
    )
    materials = []
    stats = loudness(audio)
    with TemporaryDirectory(dir=target.parent) as tmp:
        out = Path(tmp) / "video.mp4"
        args = [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            "1080x1920",
            "-framerate",
            "30",
            "-i",
            "pipe:0",
            "-i",
            str(audio),
            *soundtrack_args(stats, plan.samples / plan.sample_rate, music),
            "-vf",
            f"scale={width}:-2",
            "-ar",
            "48000",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-preset",
            "veryfast",
            "-crf",
            "19" if draft or not plan.subtitle_style else "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out),
        ]
        group_index = 0
        previous_picture = None
        outgoing_handle = iter(())
        outgoing_framing = "whole"
        outgoing_window = False
        last_key = None
        with subprocess.Popen(args, stdin=subprocess.PIPE) as writer:
            try:
                for idx, scene in enumerate(plan.scenes):
                    count = scene.end_frame - scene.start_frame
                    visual = scene.visual
                    kind = visual.kind
                    windowed = kind in {"photo", "reveal"} and visual.photo_window
                    layer_file = images.get(f"animation-layer-{idx}")
                    light = kind == "reveal" or (kind == "age" and not layer_file)
                    params = {**visual.model_dump(), "accent": plan.accent}
                    directed = None
                    if kind in {"photo", "reveal"} and visual.motion:
                        directed = DetailPicture(
                            images[visual.asset],
                            visual.motion,
                            images,
                            plan.detail_style,
                            plan.language,
                        )
                    if kind in {"photo", "reveal"}:
                        material = (
                            "live_cutaway"
                            if visual.media_type == "video"
                            else "standalone_graphic"
                            if visual.artwork
                            else "animated_photo"
                        )
                    else:
                        material = (
                            "presenter" if kind == "face" else "standalone_graphic"
                        )
                    materials.append(
                        {
                            "scene": idx + 1,
                            **(
                                {"transition": visual.transition.model_dump()}
                                if kind in {"photo", "reveal"} and visual.transition
                                else {}
                            ),
                            "material": material,
                            "frames": count,
                            **(
                                {
                                    "technique": "zoom"
                                    if directed.fallback
                                    else visual.motion.kind
                                }
                                if directed
                                else {}
                            ),
                        }
                    )
                    detail_layout = plan.detail_style and (
                        directed
                        or plan.template_version == 2
                        or (fast_edit and kind in {"photo", "reveal"})
                    )
                    transition = (
                        visual.transition if kind in {"photo", "reveal"} else None
                    )
                    if detail_layout:
                        light = False
                    with ExitStack() as stack:
                        graphic = None
                        if layer_file:
                            graphic = stack.enter_context(
                                av.open(str(layer_file), format="mov")
                            ).decode(video=0)
                        moving = None
                        if kind in {"photo", "reveal"} and visual.media_type == "video":
                            container = stack.enter_context(
                                av.open(str(images[visual.asset]), format="mov")
                            )
                            moving = container.decode(video=0)
                        still = None
                        decoder = None
                        if kind == "face" and str(idx) in faces:
                            source, offset = faces[str(idx)]
                            vf = "fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
                            if visual.crop == "close" and "presenter-office" in images:
                                vf += ",crop=940:1672:70:50,scale=1080:1920"
                            elif visual.crop == "close":
                                dimensions = subprocess.check_output(
                                    [
                                        "ffprobe",
                                        "-v",
                                        "error",
                                        "-select_streams",
                                        "v:0",
                                        "-show_entries",
                                        "stream=width,height",
                                        "-of",
                                        "csv=p=0:s=x",
                                        str(source),
                                    ],
                                    text=True,
                                )
                                w, h = map(int, dimensions.strip().split("x"))
                                if w >= 1242 and h >= 2208:
                                    vf += ",crop=940:1672:70:50,scale=1080:1920"
                            vf += ",tpad=stop_mode=clone:stop_duration=0.034"
                            decoder = stack.enter_context(
                                subprocess.Popen(
                                    [
                                        "ffmpeg",
                                        "-v",
                                        "error",
                                        "-nostdin",
                                        "-ss",
                                        str(offset / 1000),
                                        "-i",
                                        str(source),
                                        "-vf",
                                        vf,
                                        "-frames:v",
                                        str(count),
                                        "-an",
                                        "-f",
                                        "rawvideo",
                                        "-pix_fmt",
                                        "rgb24",
                                        "pipe:1",
                                    ],
                                    stdout=subprocess.PIPE,
                                )
                            )
                            stack.callback(decoder.terminate)
                        elif draft and plan.profile == "product-ugc":
                            still = ImageOps.fit(
                                photo(images[f"ugc-opening-{idx}"]), SIZE
                            ).convert("RGB")
                        elif kind == "face" and draft and "presenter-office" in images:
                            still = ImageOps.fit(
                                photo(images["presenter-office"]), SIZE
                            ).convert("RGB")
                            if visual.crop == "close":
                                still = still.crop((70, 50, 1010, 1722)).resize(
                                    SIZE, Image.Resampling.LANCZOS
                                )
                        elif kind == "face" and not draft:
                            raise ValueError("Missing synchronized presenter window")
                        for local in range(count):
                            f = scene.start_frame + local
                            progress = local / max(1, count - 1)
                            arrival = (
                                min(
                                    1,
                                    local
                                    / max(1, scene.result_frame - scene.start_frame),
                                )
                                if scene.result_frame > scene.start_frame
                                else 1
                            )
                            frame = Image.new(
                                "RGB",
                                SIZE,
                                plan.detail_style.background
                                if detail_layout
                                else g.PAPER
                                if light
                                else "#070808",
                            )
                            draw = ImageDraw.Draw(frame)
                            if graphic is not None:
                                sample = next(graphic, None)
                                if sample is None:
                                    raise ValueError("Animation ends before its scene")
                                pix = sample.reformat(format="rgba")
                                plane = pix.planes[0]
                                rgba = Image.frombytes(
                                    "RGBA",
                                    (pix.width, pix.height),
                                    bytes(plane),
                                    "raw",
                                    "RGBA",
                                    plane.line_size,
                                    1,
                                )
                                frame.paste(rgba, mask=rgba.getchannel("A"))
                            elif decoder:
                                raw = decoder.stdout.read(1080 * 1920 * 3)
                                if len(raw) != 1080 * 1920 * 3:
                                    raise ValueError("Presenter ends before its window")
                                frame = Image.frombytes("RGB", SIZE, raw)
                            elif still is not None:
                                frame.paste(still)
                            elif kind == "face":
                                g.label(
                                    draw,
                                    (540, 720),
                                    "ВЕДУЩИЙ" if plan.language == "ru" else "PRESENTER",
                                    90,
                                    "#90989A",
                                )
                            elif directed:
                                start = visual.motion_start
                                pivot = scene.result_frame - scene.start_frame
                                if fast_edit and (
                                    (
                                        directed.motion.kind == "zoom"
                                        and directed.motion.pace != "slow"
                                    )
                                    or directed.fallback
                                ):
                                    start = max(start, pivot - 8)
                                fraction = (
                                    1
                                    if local >= pivot
                                    else max(0, (local - start) / max(1, pivot - start))
                                )
                                if windowed:
                                    place_in_window(frame, directed.render(fraction))
                                else:
                                    directed.draw(frame, fraction)
                            elif kind in ("photo", "reveal"):
                                if moving is None:
                                    picture = photo(images[visual.asset])
                                else:
                                    sample = next(moving, None)
                                    if sample is None:
                                        raise ValueError(
                                            "Cutaway ends before its scene"
                                        )
                                    picture = sample.to_image().convert("RGBA")
                                if fast_edit:
                                    shot_picture(
                                        frame, picture, visual.framing, windowed
                                    )
                                else:
                                    card_frame(
                                        frame,
                                        picture,
                                        progress,
                                        arrival,
                                        kind == "reveal",
                                        visual.framing,
                                    )
                                if plan.template_version == 1 and visual.provenance:
                                    photo_credit(frame, visual.provenance.credit, light)
                            elif kind == "statement":
                                g.label(
                                    draw, (540, 705), visual.title, 170, plan.accent
                                )
                                if visual.detail:
                                    g.label(
                                        draw, (540, 940), visual.detail, 69, g.PAPER
                                    )
                            elif kind == "rate":
                                g.rate(draw, arrival, params, plan.language)
                            else:
                                curves = {
                                    "age": g.age,
                                    "money": g.money,
                                    "paths": g.paths,
                                    "calendar": g.calendar,
                                    "share": g.share,
                                }
                                # The curve's final hold starts on the result word.
                                end = {
                                    "age": 0.50,
                                    "money": 0.79,
                                    "calendar": 0.77,
                                    "share": 0.51,
                                    "paths": 1,
                                }[kind]
                                timing = arrival * end
                                if kind == "paths":
                                    pivot = scene.result_frame - scene.start_frame
                                    timing = (
                                        0.755 * arrival
                                        if local < pivot
                                        else 0.755
                                        + 0.245
                                        * (local - pivot)
                                        / max(1, count - pivot - 1)
                                    )
                                curves[kind](frame, draw, timing, params)
                            if transition and local < transition.frames:
                                extra = next(outgoing_handle, None)
                                if extra is not None:
                                    previous_picture = Image.new(
                                        "RGB", SIZE, plan.detail_style.background
                                    )
                                    shot_picture(
                                        previous_picture,
                                        extra.to_image().convert("RGBA"),
                                        outgoing_framing,
                                        outgoing_window,
                                    )
                                if (
                                    windowed
                                    and plan.scenes[idx - 1].visual.photo_window
                                ):
                                    mixed = compose_transition(
                                        previous_picture.crop(WINDOW_BOX),
                                        frame.crop(WINDOW_BOX),
                                        transition,
                                        local,
                                    )
                                    place_in_window(frame, mixed)
                                else:
                                    frame = compose_transition(
                                        previous_picture, frame, transition, local
                                    )
                            elif (
                                not fast_edit
                                and not transition
                                and (
                                    plan.profile == "story"
                                    or (
                                        plan.profile == "edit"
                                        and kind in {"photo", "reveal"}
                                    )
                                )
                                and not detail_layout
                                and previous_picture is not None
                                and local < 6
                            ):
                                frame = Image.blend(
                                    previous_picture, frame, (local + 1) / 6
                                )
                            if local == count - 1:
                                previous_picture = frame.copy()
                            ms = f * 1000 / FPS
                            while (
                                group_index + 1 < len(plan.captions)
                                and plan.words[
                                    plan.captions[group_index + 1].first
                                ].start_ms
                                <= ms
                            ):
                                group_index += 1
                            group = plan.captions[group_index]
                            if (
                                plan.words[group.first].start_ms
                                <= ms
                                < plan.words[group.last].end_ms
                            ):
                                active = max(
                                    i
                                    for i in range(group.first, group.last + 1)
                                    if plan.words[i].start_ms <= ms
                                )
                                rise = 0
                                if fast_edit and group.accent_word == active:
                                    age = int(
                                        (ms - plan.words[active].start_ms) * FPS / 1000
                                    )
                                    rise = (8, 3, 1)[age] if 0 <= age < 3 else 0
                                caption_light = light
                                if (
                                    not plan.subtitle_style
                                    and plan.detail_style
                                    and plan.detail_style.layout == "portrait"
                                    and (detail_layout or kind == "calendar")
                                ):
                                    band = frame.crop(
                                        (
                                            140,
                                            FOCUS_CAPTION_Y,
                                            940,
                                            FOCUS_CAPTION_Y + 120,
                                        )
                                    )
                                    caption_light = (
                                        band.convert("L")
                                        .resize((1, 1), Image.Resampling.BOX)
                                        .getpixel((0, 0))
                                        > 145
                                    )
                                if plan.subtitle_style:
                                    caption_light = False
                                key = (
                                    group_index,
                                    active,
                                    kind == "face",
                                    caption_light,
                                    rise,
                                )
                                if key != last_key:
                                    layer = caption_image(
                                        plan,
                                        group,
                                        active,
                                        kind == "face",
                                        caption_light,
                                        rise,
                                        font_paths,
                                    )
                                    bounds = layer.getbbox()
                                    dark_layer = None
                                    last_key = key
                                y = caption_y(
                                    plan.subtitle_style,
                                    layer.height,
                                    round(visual.caption_height * 1920)
                                    if kind == "face"
                                    else FOCUS_CAPTION_Y
                                    if detail_layout and not windowed
                                    else 1320,
                                )
                                ink = layer
                                if plan.subtitle_style and white_caption_band(
                                    frame, bounds, y, plan.subtitle_style
                                ):
                                    if dark_layer is None:
                                        dark_layer = caption_image(
                                            plan,
                                            group,
                                            active,
                                            kind == "face",
                                            True,
                                            rise,
                                            font_paths,
                                        )
                                    ink = dark_layer
                                frame.paste(ink, (0, y), ink)
                            writer.stdin.write(frame.tobytes())
                        if fast_edit and moving is not None:
                            count_after = transition_handle(plan.scenes, idx)
                            outgoing_handle = iter(list(islice(moving, count_after)))
                            outgoing_framing = visual.framing
                            outgoing_window = windowed
                        else:
                            outgoing_handle = iter(())
                        if decoder and decoder.wait():
                            raise ValueError("Cannot decode presenter")
            finally:
                writer.stdin.close()
            if writer.wait():
                raise ValueError("Reference export failed")
        probe = json.loads(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)]
            )
        )
        video = next(s for s in probe["streams"] if s["codec_type"] == "video")
        sound = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        if (
            video["codec_name"] != "h264"
            or sound["codec_name"] != "aac"
            or video["r_frame_rate"] != "30/1"
            or int(video["width"]) != width
            or int(video["height"]) != width * 16 // 9
            or abs(float(sound["duration"]) - plan.samples / plan.sample_rate) > 1 / FPS
        ):
            raise ValueError(
                "Export streams differ from the expected picture or audio clock"
            )
        if int(video["nb_frames"]) != plan.frames:
            raise ValueError("Export length differs from plan")
        rendered = loudness(out)
        report = {
            "schema_version": plan.schema_version,
            "template_version": plan.template_version,
            "audio_codec": sound["codec_name"],
            "video_codec": video["codec_name"],
            "output_audio_seconds": float(sound["duration"]),
            "width": width,
            "height": int(video["height"]),
            "fps": 30,
            "frames": plan.frames,
            "words": len(plan.words),
            "seconds": plan.samples / plan.sample_rate,
            "words_per_minute": 60 * len(plan.words) * plan.sample_rate / plan.samples,
            "materials": materials,
            "video_cutaways": [
                i + 1
                for i, s in enumerate(plan.scenes)
                if s.visual.kind in {"photo", "reveal"}
                and s.visual.media_type == "video"
            ],
            "face_windows": [
                {"start_frame": s.start_frame, "end_frame": s.end_frame}
                for s in plan.scenes
                if s.visual.kind == "face"
            ],
            "presenter_seconds": sum(
                s.end_frame - s.start_frame
                for s in plan.scenes
                if s.visual.kind == "face"
            )
            / FPS,
            "integrated_lufs": float(rendered["input_i"]),
            "true_peak_dbtp": float(rendered["input_tp"]),
            "draft": draft,
            "audio_sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
        }
        if music:
            report["music"] = music[0]
        out.replace(target)
        return report


def phone_review(film, plan):
    """Three actual decoded MP4 frames per scene, preserving phone viewing size."""
    targets = {}
    for index, scene in enumerate(plan.scenes, start=1):
        frames = (scene.start_frame, scene.result_frame, scene.end_frame - 1)
        for column, at in enumerate(frames):
            targets.setdefault(at, []).append((index, column))
    sheets = {}
    with av.open(film, format="mov") as container:
        for at, frame in enumerate(container.decode(video=0)):
            if at not in targets:
                continue
            picture = frame.to_image().resize((360, 640), Image.Resampling.LANCZOS)
            for index, column in targets.pop(at):
                if index not in sheets:
                    sheets[index] = Image.new("RGB", (1080, 640))
                sheets[index].paste(picture, (column * 360, 0))
                if column == 2:
                    buf = BytesIO()
                    sheets.pop(index).save(buf, "JPEG", quality=91)
                    yield f"phone-scene-{index:02}.jpg", buf.getvalue()
    if targets:
        raise ValueError("Final MP4 ended before all scene checkpoints")


def main():
    parser = argparse.ArgumentParser(
        description="Render a saved reference edit offline"
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--draft", action="store_true")
    args = parser.parse_args()
    folder = args.folder
    plan = ReferencePlan.model_validate_json((folder / "edit-plan.json").read_bytes())
    assets = json.loads((folder / "assets.json").read_bytes())
    faces = {
        k: (folder / v["file"], v["offset_ms"]) for k, v in assets["faces"].items()
    }
    report = render_files(
        plan,
        folder / "narration.wav",
        {k: folder / v for k, v in assets["images"].items()},
        faces,
        folder / ("draft.mp4" if args.draft else "final.mp4"),
        draft=args.draft,
        music=(assets["music"], folder / "music.mp3") if "music" in assets else None,
    )
    if plan.detail_style and not args.draft:
        for name, data in phone_review(str(folder / "final.mp4"), plan):
            (folder / name).write_bytes(data)
    (folder / ("draft-report.json" if args.draft else "validation.json")).write_text(
        json.dumps(report, indent=2)
    )


def photo_credit(frame, credit, light):
    g.label(
        ImageDraw.Draw(frame),
        (540, 1640),
        " ".join(credit.split()),
        34,
        g.INK if light else g.PAPER,
    )


class ReferenceMedia:
    def prepare_cutaway(
        self, data: bytes, mime: str, frames: int, handle: int = 0
    ) -> tuple[bytes, bytes]:
        """Pin a silent, frame-counted excerpt and a representative frame for review."""
        from app.infrastructure.video.video_edit import ffmpeg

        demuxer = {"video/mp4": "mov", "video/webm": "matroska", "video/ogg": "ogg"}[
            mime
        ]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "source").write_bytes(data)
            try:
                ffmpeg(
                    folder,
                    [
                        "-f",
                        demuxer,
                        "-i",
                        "source",
                        "-map",
                        "0:v:0",
                        "-an",
                        "-vf",
                        "fps=30,scale=952:1100:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                        "-frames:v",
                        str(frames + handle),
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-threads",
                        "2",
                        "-pix_fmt",
                        "yuv420p",
                        "-movflags",
                        "+faststart",
                        "cutaway.mp4",
                    ],
                )
                with av.open(str(folder / "cutaway.mp4"), format="mov") as clip:
                    if clip.streams.video[0].frames < frames:
                        raise ValueError("Cutaway does not cover the scene")
                sample = ffmpeg(
                    folder,
                    [
                        "-ss",
                        str((frames // 2) / FPS),
                        "-i",
                        "cutaway.mp4",
                        "-frames:v",
                        "1",
                        "-vcodec",
                        "mjpeg",
                        "-f",
                        "image2pipe",
                        "pipe:1",
                    ],
                )
                return (folder / "cutaway.mp4").read_bytes(), sample
            except (
                subprocess.CalledProcessError,
                subprocess.TimeoutExpired,
                av.FFmpegError,
            ) as error:
                raise ValueError("Cannot decode cutaway") from error

    def photo_trial(self, plan, scene, data, credit, references=None):
        from app.infrastructure.video.asset_preview import preview_jpeg

        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as raw:
            check_size(*raw.size)
            fmt = Image.MIME[raw.format]
            original = preview_jpeg(ImageOps.exif_transpose(raw).convert("RGB"))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate"
            path.write_bytes(data)
            # Use the real caption group for an audible word inside the scene.
            word = scene.result_word
            group = next(c for c in plan.captions if c.first <= word <= c.last)
            fast_edit = plan.template_version == 4
            light = scene.visual.kind == "reveal" and not fast_edit
            layer = caption_image(plan, group, group.last, False, light)
            layouts = {}
            if scene.visual.motion:
                paths = {}
                for index, (key, value) in enumerate((references or {}).items()):
                    paths[key] = Path(tmp) / str(index)
                    paths[key].write_bytes(value)
                picture = DetailPicture(
                    path, scene.visual.motion, paths, plan.detail_style, plan.language
                )
                if picture.fallback:
                    raise ValueError("Use an ordinary crop for these layers")
                layer = caption_image(plan, group, group.last, False, False)
                for key, progress in (("whole", 0), ("detail", 1)):
                    frame = Image.new("RGB", SIZE, plan.detail_style.background)
                    if scene.visual.photo_window:
                        place_in_window(frame, picture.render(progress))
                    else:
                        picture.draw(frame, progress)
                    frame.paste(
                        layer,
                        (
                            0,
                            caption_y(
                                plan.subtitle_style,
                                layer.height,
                                1320 if scene.visual.photo_window else FOCUS_CAPTION_Y,
                            ),
                        ),
                        layer,
                    )
                    layouts[key] = preview_jpeg(
                        frame.resize((360, 640), Image.Resampling.LANCZOS)
                    )
                return fmt, original, layouts
            for framing in ("whole", "detail"):
                if fast_edit:
                    frame = Image.new("RGB", SIZE, plan.detail_style.background)
                    shot_picture(frame, photo(path), framing, scene.visual.photo_window)
                else:
                    frame = Image.new("RGB", SIZE, g.PAPER if light else "#070808")
                    card_frame(frame, photo(path), 0.5, 1, light, framing)
                frame.paste(
                    layer,
                    (
                        0,
                        caption_y(
                            plan.subtitle_style,
                            layer.height,
                            FOCUS_CAPTION_Y
                            if fast_edit and not scene.visual.photo_window
                            else 1320,
                        ),
                    ),
                    layer,
                )
                if plan.template_version == 1:
                    photo_credit(frame, credit, light)
                layouts[framing] = preview_jpeg(frame)
            photo.cache_clear()
        return fmt, original, layouts

    def office_photo(self, data):
        with Image.open(BytesIO(data), formats=["PNG"]) as raw:
            check_size(*raw.size)
            unit = min(raw.width // 9, raw.height // 16)
            if not unit:
                raise ValueError("Presenter photograph is too small")
            size = (9 * unit, 16 * unit)
            image = ImageOps.fit(raw.convert("RGB"), size, Image.Resampling.LANCZOS)
            out = BytesIO()
            image.save(out, format="PNG")
            return out.getvalue()

    def portrait(self, data):
        with Image.open(BytesIO(data)) as raw:
            check_size(*raw.size)
            im = ImageOps.exif_transpose(raw).convert("RGB")
            im.thumbnail((1920, 1920))
            out = BytesIO()
            im.save(out, format="PNG")
            return out.getvalue()

    def animation_files(self, scene, catalog, accent, language, *, style_examples=None):
        from app.infrastructure.animations.renderer import WORKER, render_animation
        from app.infrastructure.database.repositories.editing_catalog import (
            animation_entry,
        )
        from app.infrastructure.editing.subtitle_fonts import REFERENCE_FONTS, font_data

        visual = scene.visual
        versions = {}
        if visual.kind == "animation":
            selected = (
                {
                    "name": scene.direction or "Custom animation",
                    **visual.generated.model_dump(),
                }
                if visual.generated
                else catalog[visual.template_id]
            )
            code = selected["code"]
            params = visual.parameters(selected["config"]["params"])
            if visual.template_id in catalog:
                original = catalog[visual.template_id]
                versions = original.get(
                    "versions", {"preset": original.get("document_version")}
                )
            title = selected["name"]
            english = selected.get("english")
        else:
            builtin = animation_entry(visual.kind)
            code = builtin["code"]
            params = {
                **visual.model_dump(exclude={"kind"}),
                "accent": accent,
                "language": language,
            }
            title = builtin["name"]
            english = builtin["english"]
        frames = scene.end_frame - scene.start_frame
        result = scene.result_frame - scene.start_frame
        preview, layer = render_animation(code, params, frames, result, layer=True)
        metadata = {
            "name": title,
            "english": english,
            "fps": 30,
            "width": 1080,
            "height": 1920,
            "start_frame": scene.start_frame,
            "end_frame": scene.end_frame,
            "frames": frames,
            "result_frame": result,
            "params": params,
            "versions": versions,
            **({"style_examples": style_examples} if style_examples else {}),
            **(
                {"template_id": visual.template_id}
                if visual.kind == "animation"
                else {}
            ),
            "source_sha256": hashlib.sha256(code.encode()).hexdigest(),
        }
        return [
            ("animation.py", "document", "plain", code.encode()),
            (
                "params.json",
                "document",
                "plain",
                json.dumps(metadata, ensure_ascii=False, indent=2).encode(),
            ),
            ("frame_worker.py", "document", "plain", WORKER.read_bytes()),
            *((name, "file", "font/ttf", font_data(name)) for name in REFERENCE_FONTS),
            ("preview.mp4", "video", "video/mp4", preview),
            ("layer.mov", "file", "video/quicktime", layer),
        ]

    def render(self, plan, audio, images, faces, draft, *, music=None):
        with TemporaryDirectory(prefix="cm-reference-") as tmp:
            folder = Path(tmp)
            master = folder / "narration.wav"
            master.write_bytes(audio)
            pictures = {}
            for i, (key, data) in enumerate(images.items()):
                path = folder / f"photo-{i}"
                path.write_bytes(data)
                pictures[key] = path
            windows = {}
            for key, (data, offset) in faces.items():
                path = folder / f"face-{key}"
                path.write_bytes(data)
                windows[key] = (path, offset)
            out = folder / "film.mp4"
            soundtrack = None
            if music:
                mix, data = music
                track = folder / "music.mp3"
                track.write_bytes(data)
                soundtrack = (mix, track)
            report = render_files(
                plan, master, pictures, windows, out, draft=draft, music=soundtrack
            )
            photo.cache_clear()
            return out.read_bytes(), report

    def phone_review(self, film, plan):
        return dict(phone_review(BytesIO(film), plan))

    def preview(self, film):
        from app.infrastructure.video.video_edit import ffmpeg

        with TemporaryDirectory(prefix="cm-ref-preview-") as tmp:
            folder = Path(tmp)
            (folder / "film.mp4").write_bytes(film)
            ffmpeg(
                folder,
                [
                    "-i",
                    "film.mp4",
                    "-vf",
                    "scale=360:640",
                    "-c:v",
                    "libx264",
                    "-crf",
                    "23",
                    "-c:a",
                    "copy",
                    "-movflags",
                    "+faststart",
                    "preview.mp4",
                ],
            )
            return (folder / "preview.mp4").read_bytes()


if __name__ == "__main__":
    main()
