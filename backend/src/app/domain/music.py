from io import BytesIO

import av

from app.domain.knowledge import InvalidNodeOperation

DEFAULT_MUSIC_VOLUME = 0.2


def mp3_duration_ms(data: bytes) -> int:
    try:
        with av.open(BytesIO(data), format="mp3") as media:
            stream = media.streams.audio[0]
            if stream.codec_context.codec.name not in {"mp3", "mp3float"}:
                raise ValueError
            # Count decoded samples so encoder padding cannot be selected as a cue.
            samples = sum(frame.samples for frame in media.decode(stream))
            duration = samples * 1000 // stream.codec_context.sample_rate
            if duration > 0:
                return duration
    except (av.FFmpegError, IndexError, ValueError, ZeroDivisionError) as error:
        raise InvalidNodeOperation("Не удалось прочитать MP3-файл.") from error
    raise InvalidNodeOperation("Не удалось прочитать MP3-файл.")


def check_start(start: int, duration: int) -> None:
    if not 0 <= start < duration:
        raise InvalidNodeOperation("Время начала должно быть в пределах трека.")
