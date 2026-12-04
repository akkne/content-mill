from app.infrastructure.providers.media.polza_media import PolzaMedia, image_input


class PolzaVeoFast:
    def __init__(self, api: PolzaMedia):
        self.api = api

    def submit(self, prompt: str, frame: bytes) -> str:
        return self.submit_shot(prompt, frame, [])

    def submit_shot(self, prompt: str, opening: bytes, products: list[bytes]) -> str:
        if len(products) > 2:
            raise ValueError(
                "Veo accepts up to two product images alongside the opening"
            )
        return self.api.submit(
            "google/veo3_fast",
            {
                "prompt": prompt,
                "aspect_ratio": "9:16",
                "images": [
                    image_input(opening, "image/png"),
                    *(image_input(p, "image/jpeg") for p in products),
                ],
                "generationType": "REFERENCE_2_VIDEO"
                if products
                else "FIRST_AND_LAST_FRAMES_2_VIDEO",
                "enableTranslation": "false",
            },
        )

    def collect(self, operation: str) -> bytes | None:
        return self.api.collect(operation, 64 * 1024 * 1024, "clip_rejected")
