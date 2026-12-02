"""Render the approved script once and align it on the recording's clock."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, Field

from app.application.videos.production import (
    ProductionError,
    VideoProduction,
    document,
    model_json,
)
from app.application.videos.reel import caption_phrases
from app.application.videos.reel_media import Word
from app.application.videos.references import planning_stage
from app.domain.video import Video
from app.domain.voice import narration_window_ms


class WordInterval(BaseModel):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)


class NarrationTiming(BaseModel):
    intervals: list[WordInterval] = Field(min_length=1)

    def words(self, tokens: list[str], length: int) -> list[Word]:
        words = []
        previous = 0
        for text, span in zip(tokens, self.intervals, strict=True):
            if not previous <= span.start_ms < span.end_ms <= length:
                raise ValueError("Overlapping or out-of-recording word interval")
            words.append(Word(text=text, **span.model_dump()))
            previous = span.end_ms
        return words


def prepare_narration(job: VideoProduction, video: Video):
    settings = video.settings
    state = settings["production"]
    stage = state["stage"]
    if stage != "collect_narration" and job.timing_model is None:
        raise ProductionError("codex_unavailable")
    if stage == "narration":
        if not job.speech:
            raise ProductionError("speech_unavailable")
        operation = job.speech.submit_line(
            settings["narrator"], video.script, UUID(state["narration_request"])
        )
        state.update(
            stage="collect_narration",
            operation=operation,
            submitted=datetime.now(UTC).isoformat(),
        )
        return [], 5
    if stage == "collect_narration":
        if not job.speech:
            raise ProductionError("speech_unavailable")
        audio = job.speech.collect_line(state["operation"])
        if audio is None:
            if datetime.now(UTC) - datetime.fromisoformat(
                state["submitted"]
            ) > timedelta(minutes=30):
                raise TimeoutError
            return [], 10
        track, length = job.editor.narration_track(audio)
        state.pop("operation")
        seconds = settings["duration"]
        minimum, maximum = narration_window_ms(seconds)
        if length <= 0:
            raise ValueError("Empty narration track")
        if not minimum <= length <= maximum:
            words = sum(
                any(c.isalnum() for c in token) for token in video.script.split()
            )
            state["narration_measurement"] = {
                "recorded_ms": length,
                "target_words": max(1, round(words * seconds * 1000 / length)),
            }
            state.pop("narration_request", None)
            if state.pop("allow_narration_revision", False):
                state["stage"] = "script"
            else:
                video.status = "draft"
                state["stage"] = "narration"
            return [], 0
        state.pop("narration_measurement", None)
        state.pop("allow_narration_revision", None)
        state.update(stage="narration_timing", reel_ms=length)
        return [("narration.wav", "audio", "audio/wav", track)], 0

    version = state["files"]["narration.wav"]["version"]
    audio = job.artifact(video, "narration.wav")
    language = "ru" if settings["language"] == "Русский" else "en"
    if "recognized-words.json" in state["files"]:
        anchors = [
            Word.model_validate(w)
            for w in json.loads(job.artifact(video, "recognized-words.json"))
        ]
    else:
        anchors = job.reel_media.transcribe(audio, "audio/wav", language)
    if not anchors:
        raise ProductionError("no_speech")
    tokens = video.script.split()
    payload = {
        "audio_version": version,
        "duration_ms": state["reel_ms"],
        "script_tokens": tokens,
        "recognized_words": [w.model_dump() for w in anchors],
    }
    for attempt in range(2):
        try:
            alignment = model_json(
                job.timing_model.generate_storyboard,
                NarrationTiming,
                "Align the entire approved narration with the actual recording. Inspect the audio using "
                "inspect_material(audio_version, at_ms), in successive eight-second windows. Use the supplied "
                "word recognition times as acoustic anchors. Account for pauses, numbers and recognition "
                "errors. Return one chronological millisecond interval per script_token in exact order. "
                "If the recording does not contain the script, return an empty list. Schema is in the input.",
                payload,
                [],
                [(version, "audio/wav", audio)],
            )
            words = alignment.words(tokens, state["reel_ms"])
            break
        except ValueError as error:
            if attempt:
                raise
            payload["correction"] = str(error)[:600]
    state["stage"] = planning_stage(settings)
    return [
        document("transcript.json", [w.model_dump() for w in words]),
        document("captions.json", [p.model_dump() for p in caption_phrases(words)]),
    ], 0
