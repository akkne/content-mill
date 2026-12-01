"""Rebuild this edition's gallery MP4s using the same Linux worker as the editor."""

from pathlib import Path

from app.infrastructure.animations.renderer import render_animation

from . import ARTWORK, preset_source


def main():
    directory = Path(__file__).with_name("samples")
    directory.mkdir(exist_ok=True)
    for slug in ARTWORK:
        source = preset_source(slug)
        config = source.config
        preview, _ = render_animation(
            source.code, config.params, config.frames, config.result_frame
        )
        (directory / f"{slug}.mp4").write_bytes(preview)


if __name__ == "__main__":
    main()
