import ctypes.util
import io
import shutil
import sys

import av
import pytest
from app.domain.knowledge import InvalidNodeOperation
from app.infrastructure.animations.presets import preset_source
from app.infrastructure.animations.renderer import render_animation

pytestmark = pytest.mark.skipif(
    sys.platform != "linux"
    or not shutil.which("ffmpeg")
    or not ctypes.util.find_library("seccomp"),
    reason="Requires the Linux animation executor",
)


def test_transparent_export_and_black_preview():
    source = preset_source("ring")
    preview, layer = render_animation(
        source.code, source.config.params, 5, 3, layer=True
    )
    with av.open(io.BytesIO(layer)) as container:
        frames = list(container.decode(video=0))
        assert len(frames) == 5
        plane = frames[-1].reformat(format="rgba").planes[0]
        assert bytes(plane)[:4] == bytes(4)
    with av.open(io.BytesIO(preview)) as container:
        assert not container.streams.audio and container.streams.video[0].frames == 5


def test_worker_cannot_read_a_host_file():
    with pytest.raises(InvalidNodeOperation):
        render_animation(
            'def draw_frame(image, frame, frames, result_frame, params):\n    open("/etc/hostname").read()',
            {},
            2,
            1,
        )
