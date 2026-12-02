"""Run user code outside the web process. Only fixed-size pixels cross the boundary."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from app.domain.knowledge import InvalidNodeOperation
from app.infrastructure.editing.subtitle_fonts import REFERENCE_FONTS, font_data

WORKER = Path(__file__).with_name("frame_worker.py")
slots = BoundedSemaphore(2)


def render_animation(code, params, frames, result_frame, *, layer=False):
    if (
        not 1 <= frames <= 3600
        or not 0 <= result_frame < frames
        or len(code.encode()) > 64000
    ):
        raise InvalidNodeOperation("Проверьте код и длительность анимации.")
    width = 1080 if layer else 360
    job = {
        "code": code,
        "params": params,
        "frames": frames,
        "result_frame": result_frame,
        "width": width,
    }
    if not slots.acquire(timeout=15):
        raise InvalidNodeOperation("Исполнитель анимаций занят. Повторите позже.")
    try:
        with TemporaryDirectory(prefix="cm-animation-") as tmp:
            path = Path(tmp)
            for name in REFERENCE_FONTS:
                (path / name).write_bytes(font_data(name))
            source = path / "input.json"
            source.write_text(json.dumps(job, ensure_ascii=False))
            output = path / "layer.mov"
            preview = path / "preview.mp4"
            with source.open("rb") as data, (path / "error").open("wb") as errors:
                worker = subprocess.Popen(
                    [sys.executable, "-I", str(WORKER)],
                    stdin=data,
                    stdout=subprocess.PIPE,
                    stderr=errors,
                    cwd=path,
                    env={"LANG": "C.UTF-8"},
                )
                try:
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-nostdin",
                            "-v",
                            "error",
                            "-f",
                            "rawvideo",
                            "-pixel_format",
                            "rgba",
                            "-video_size",
                            f"{width}x{width * 16 // 9}",
                            "-framerate",
                            "30",
                            "-i",
                            "pipe:0",
                            "-an",
                            "-frames:v",
                            str(frames + 1),
                            "-c:v",
                            "qtrle",
                            "-threads",
                            "1",
                            "-fs",
                            "64000000",
                            str(output),
                        ],
                        stdin=worker.stdout,
                        stderr=subprocess.DEVNULL,
                        timeout=110,
                        check=True,
                    )
                    worker.stdout.close()
                    if worker.wait(timeout=5):
                        reason = (
                            (path / "error").read_text(errors="replace")[:400].strip()
                        )
                        raise InvalidNodeOperation("Ошибка рендера анимации. " + reason)
                finally:
                    worker.kill()
                    worker.wait()
                    worker.stdout.close()
            count = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=nb_frames",
                    "-of",
                    "csv=p=0",
                    str(output),
                ],
                timeout=10,
            ).strip()
            if int(count) != frames:
                raise InvalidNodeOperation(
                    "Число кадров анимации не совпало с заданием."
                )
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-i",
                    str(output),
                    "-f",
                    "lavfi",
                    "-i",
                    "color=black:s=360x640:r=30",
                    "-filter_complex",
                    "[0:v]scale=360:640[fg];[1:v][fg]overlay=shortest=1",
                    "-frames:v",
                    str(frames),
                    "-an",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(preview),
                ],
                check=True,
                timeout=90,
                stderr=subprocess.DEVNULL,
            )
            return preview.read_bytes(), output.read_bytes() if layer else b""
    except (subprocess.SubprocessError, ValueError) as exc:
        raise InvalidNodeOperation(
            "Не удалось отрисовать анимацию за отведённое время."
        ) from exc
    finally:
        slots.release()
