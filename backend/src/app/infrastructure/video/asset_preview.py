from io import BytesIO

import av
from PIL import Image, ImageOps, UnidentifiedImageError

from app.domain.knowledge import InvalidNodeOperation


def check_size(width: int, height: int) -> None:
    if not width or not height or width * height > 32_000_000:
        raise InvalidNodeOperation("Размер кадра превышает предел предпросмотра")


def preview_jpeg(picture: Image.Image) -> bytes:
    picture.thumbnail((768, 768))
    output = BytesIO()
    picture.convert("RGB").save(output, "JPEG", quality=80)
    return output.getvalue()


def open_video(data: bytes, mime: str):
    return av.open(
        BytesIO(data),
        format={"video/mp4": "mov", "video/webm": "matroska"}[mime],
        options={"protocol_whitelist": "pipe"},
    )


class AssetPreview:
    def reference_frames(self, data: bytes, mime: str) -> list[tuple[int, bytes]]:
        if not mime.startswith("video/"):
            return [(0, self.render(data, mime))]
        # Packet times also exist in browser WebM recordings without duration metadata.
        with open_video(data, mime) as container:
            stream = container.streams.video[0]
            check_size(stream.width, stream.height)
            first, last = None, None
            for packet in container.demux(stream):
                if packet.pts is not None:
                    first = packet.pts if first is None else min(first, packet.pts)
                    last = packet.pts if last is None else max(last, packet.pts)
        if first is None or last is None:
            raise ValueError("Reference video has no timed frames")
        targets = sorted({first + (last - first) * i // 5 for i in range(6)})
        samples = []
        with open_video(data, mime) as container:
            for frame in container.decode(video=0):
                if frame.pts is None or frame.pts < targets[0]:
                    continue
                check_size(frame.width, frame.height)
                at_ms = round((frame.pts - first) * frame.time_base * 1000)
                samples.append((at_ms, preview_jpeg(frame.to_image())))
                while targets and frame.pts >= targets[0]:
                    targets.pop(0)
                if not targets:
                    break
        if not samples:
            raise ValueError("Reference video has no visible frames")
        return samples

    def motion_strip(self, data: bytes) -> tuple[list[int], bytes]:
        samples = self.reference_frames(data, "video/mp4")
        if len(samples) < 2:
            raise InvalidNodeOperation(
                "Для референса движения нужны кадры из разных моментов MP4."
            )
        positions = sorted({round(i * (len(samples) - 1) / 3) for i in range(4)})
        width, height = 270, 480
        strip = Image.new("RGB", ((width + 4) * len(positions) - 4, height), "#333333")
        timestamps = []
        for column, index in enumerate(positions):
            at_ms, jpeg = samples[index]
            with Image.open(BytesIO(jpeg)) as image:
                image.thumbnail((width, height))
                strip.paste(
                    image,
                    (
                        column * (width + 4) + (width - image.width) // 2,
                        (height - image.height) // 2,
                    ),
                )
            timestamps.append(at_ms)
        output = BytesIO()
        strip.save(output, "JPEG", quality=88)
        return timestamps, output.getvalue()

    def render(self, data: bytes, mime: str, *, at_ms: int = 0) -> bytes:
        try:
            if mime.startswith("video/"):
                with open_video(data, mime) as container:
                    stream = container.streams.video[0]
                    check_size(stream.width, stream.height)
                    if at_ms:
                        pts = (stream.start_time or 0) + int(
                            at_ms / 1000 / stream.time_base
                        )
                        container.seek(pts, stream=stream)
                        frame = next(
                            frame
                            for frame in container.decode(stream)
                            if frame.pts is not None and frame.pts >= pts
                        )
                    else:
                        frame = next(container.decode(stream))
                    check_size(frame.width, frame.height)
                    picture = frame.to_image()
            else:
                with Image.open(
                    BytesIO(data), formats=["PNG", "JPEG", "WEBP"]
                ) as source:
                    check_size(*source.size)
                    source.thumbnail((768, 768))
                    picture = ImageOps.exif_transpose(source)
            return preview_jpeg(picture)
        except (
            av.FFmpegError,
            UnidentifiedImageError,
            OSError,
            ValueError,
            KeyError,
            IndexError,
            StopIteration,
            Image.DecompressionBombError,
        ) as error:
            raise InvalidNodeOperation(
                "Не удалось получить кадр для предпросмотра"
            ) from error
