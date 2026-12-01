"""Each finish must remain visible against the dark preview at phone size."""

from itertools import combinations

from app.domain.subtitles import SubtitleStyle
from app.infrastructure.video.subtitle_layer import styled_layer
from PIL import Image, ImageChops


def test_caption_finishes_are_distinct_at_phone_size():
    words = [("БЕЛЫЙ", False, True), ("АКЦЕНТ", True, True)]
    frames = []
    for finish in ("outline", "shadow", "depth"):
        layer = styled_layer(words, SubtitleStyle(finish=finish))
        frame = Image.new("RGB", layer.size, "#101012")
        frame.paste(layer, mask=layer)
        frames.append(frame.resize((360, layer.height // 3), Image.Resampling.LANCZOS))
    for first, second in combinations(frames, 2):
        difference = ImageChops.difference(first, second).convert("L")
        assert sum(difference.histogram()[16:]) > 120
