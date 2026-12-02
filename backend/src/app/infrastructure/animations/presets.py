from app.application.videos.animation_types import AnimationSource
from app.infrastructure.starter_prompts.templates import load_catalog


def preset_source(kind: str) -> AnimationSource:
    return AnimationSource.model_validate(load_catalog().preset("animation", kind))
