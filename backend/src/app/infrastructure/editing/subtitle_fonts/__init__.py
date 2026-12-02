from app.infrastructure.starter_prompts.templates import load_catalog


def font_data(name):
    return load_catalog().read("fonts/" + name)
