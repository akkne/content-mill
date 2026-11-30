"""Render a single Python layer. The parent supplies JSON on stdin and consumes raw RGBA."""

import ctypes
import errno
import json
import math
import os
import resource
import sys
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def isolate():
    if sys.platform != "linux":
        raise RuntimeError("Animation rendering requires Linux")
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_rule_add.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
    for kind, limit in (
        (resource.RLIMIT_CPU, 60),
        (resource.RLIMIT_AS, 512 << 20),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_FSIZE, 4096),
    ):
        resource.setrlimit(kind, (limit, limit))
    if ctypes.CDLL(None).prctl(38, 1, 0, 0, 0) != 0:
        raise RuntimeError("Could not set no_new_privs")
    ctx = lib.seccomp_init(0x00050000 | errno.EPERM)
    if not ctx:
        raise RuntimeError("Could not initialize seccomp")
    for call in [
        "read",
        "write",
        "close",
        "exit",
        "exit_group",
        "brk",
        "mmap",
        "mremap",
        "munmap",
        "mprotect",
        "madvise",
        "futex",
        "clock_gettime",
        "rt_sigreturn",
        "rt_sigprocmask",
        "getpid",
        "gettid",
    ]:
        number = lib.seccomp_syscall_resolve_name(call.encode())
        if number >= 0 and lib.seccomp_rule_add(ctx, 0x7FFF0000, number, 0):
            raise RuntimeError("Could not configure seccomp")
    if lib.seccomp_load(ctx):
        raise RuntimeError("Could not activate seccomp")


def main():
    job = json.load(sys.stdin)
    fonts = Path(__file__).resolve().parent.parent / "video/reference_fonts"
    if not fonts.is_dir():  # Exported scene folder, or a standalone Linux installation.
        fonts = Path("/usr/share/fonts/truetype/dejavu")
    faces = [
        (fonts / name).read_bytes()
        for name in ("DejaVuSans-Bold.ttf", "DejaVuSerif-Italic.ttf")
    ]

    @lru_cache(maxsize=128)
    def font(size, italic=False):
        return ImageFont.truetype(
            BytesIO(faces[bool(italic)]), max(1, min(700, int(size)))
        )

    image = Image.new("RGBA", (16, 16))
    ImageDraw.Draw(image).text((0, 0), "A", font=font(12))
    image.tobytes()
    sys.stdin.close()
    isolate()
    environment = {"Image": Image, "ImageDraw": ImageDraw, "math": math, "font": font}
    exec(compile(job["code"], "animation.py", "exec"), environment)  # noqa: S102 - isolated Linux worker
    visible = False
    for frame in range(job["frames"]):
        image = Image.new("RGBA", (1080, 1920))
        environment["draw_frame"](
            image, frame, job["frames"], job["result_frame"], job["params"]
        )
        alpha_min, alpha_max = image.getchannel("A").getextrema()
        if alpha_min == 255:
            raise ValueError("Draw only the object on the transparent canvas")
        visible = visible or alpha_max > 0
        if frame == job["frames"] - 1 and not visible:
            raise ValueError("All animation frames are empty")
        if job["width"] != 1080:
            image = image.resize(
                (job["width"], job["width"] * 16 // 9), Image.Resampling.LANCZOS
            )
        sys.stdout.buffer.write(image.tobytes())


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - report user script errors at the process boundary
        sys.stderr.write(f"{type(error).__name__}: {str(error)[:400]}\n")
        sys.exit(1)
