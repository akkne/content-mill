from dataclasses import dataclass

DEFAULT_SPEED = 1.1
DEFAULT_STYLE = 0.4


@dataclass(frozen=True)
class VoiceDelivery:
    speed: float = DEFAULT_SPEED
    style: float = DEFAULT_STYLE


DEFAULT_DELIVERY = VoiceDelivery()


def narration_window_ms(seconds: int) -> tuple[int, int]:
    return seconds * 900, seconds * 1100


def narration_word_target(seconds: int, speed: float) -> int:
    # Pilot narration at 1.05×: 78 words in 33.672 s, about 132 wpm at 1×.
    return round(seconds * 132 / 60 * speed)
