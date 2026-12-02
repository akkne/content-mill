"""Gallery readers for the published S3 release."""

from app.infrastructure.starter_prompts.templates import load_catalog


def catalog_entries(kind):
    return load_catalog().presets(kind)


def animation_entry(slug):
    return load_catalog().preset("animation", slug)


def catalog_preview(kind, slug):
    return load_catalog().preview(kind, slug)
