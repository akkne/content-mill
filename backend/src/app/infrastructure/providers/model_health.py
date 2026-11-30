import json
import os
import subprocess
from functools import partial
from pathlib import Path

import httpx

from app.application.model_health import ModelProbe, Status
from app.infrastructure.providers.media.heygen_avatar6 import HeyGenAvatar6
from app.infrastructure.providers.media.heygen_lipsync import HeyGenLipSync
from app.infrastructure.providers.media.heygen_video import HeyGenVideo
from app.infrastructure.providers.media.polza_nano_banana import PolzaNanoBanana21
from app.infrastructure.providers.text.astra_script import AstraCli
from app.infrastructure.providers.text.claude_script import ClaudeCodeCli, ClaudeScript
from app.infrastructure.providers.text.codex_script import CodexCli, CodexScript
from app.infrastructure.providers.text.polza_opus import PolzaOpus


def result(ok: bool) -> Status:
    return "available" if ok else "unavailable"


def metadata(url: str, headers: dict):
    response = httpx.get(url, headers=headers, timeout=5)
    response.raise_for_status()
    return response.json()


def text_access(adapter) -> Status:
    if adapter is None:
        return "unconfigured"
    if isinstance(adapter, (ClaudeCodeCli, ClaudeScript)):
        data = metadata(
            "https://api.anthropic.com/v1/models/" + ClaudeScript.model,
            {"x-api-key": adapter.key, "anthropic-version": "2023-06-01"},
        )
        return result(data["id"] == ClaudeScript.model)

    if isinstance(adapter, CodexCli) and adapter.auth_file is not None:
        auth = json.loads(adapter.auth_file.read_text())
        if auth["auth_mode"] != "chatgpt":
            return "unconfigured"
        tokens = auth["tokens"]
        version = subprocess.check_output(
            ["codex", "--version"], text=True, timeout=3
        ).split()[-1]
        headers = {"Authorization": "Bearer " + tokens["access_token"]}
        if tokens.get("account_id"):
            headers["ChatGPT-Account-Id"] = tokens["account_id"]
        data = metadata(
            "https://chatgpt.com/backend-api/codex/models?client_version=" + version,
            headers,
        )
        return result(any(m["slug"] == adapter.model_id for m in data["models"]))

    if isinstance(adapter, (CodexCli, CodexScript)):
        model = adapter.model_id if isinstance(adapter, CodexCli) else adapter.model
        data = metadata(
            "https://api.openai.com/v1/models/" + model,
            {"Authorization": "Bearer " + adapter.key},
        )
        return result(data["id"] == model)
    return "unconfigured"


def polza(model: str) -> Status:
    key = os.getenv("POLZA_API_KEY", "").strip()
    if not key:
        return "unconfigured"
    headers = {"Authorization": "Bearer " + key}
    # The public catalog alone does not verify the account can make requests.
    balance = metadata("https://polza.ai/api/v1/balance", headers)
    if float(balance["available"]) <= 0:
        return "unavailable"
    catalog = metadata("https://polza.ai/api/v1/models", headers)
    return result(any(m["id"] == model for m in catalog["data"]))


def heygen(path: str, selector: dict, missing: str) -> Status:
    key = os.getenv("HEYGEN_API_KEY", "").strip()
    if not key:
        return "unconfigured"
    # Each authenticated generation route validates mandatory inputs before ordering.
    response = httpx.post(
        "https://api.heygen.com/v3/" + path,
        headers={"X-Api-Key": key},
        json=selector,
        timeout=5,
    )
    if response.status_code != 400:
        return "unavailable"
    error = response.json()["error"]
    return result(
        error.get("code") == "invalid_parameter" and error.get("param") == missing
    )


def elevenlabs() -> Status:
    key = os.getenv("LUMEAN_API_KEY", "").strip()
    if not key:
        return "unconfigured"
    headers = {"X-API-KEY": key}
    base = "https://api.lumean.app/api/public/"
    service = metadata(base + "services", headers)["data"]["elevenlabs"]
    if service["state"] != "available" or service["status"] is not True:
        return "unavailable"
    data = metadata(
        base + "templates/config-options?service=elevenlabs",
        headers,
    )
    return result(
        data["success"] is True
        and "eleven_multilingual_v2"
        in data["data"]["tts_settings"]["model_id"]["options"]
    )


def whisper() -> Status:
    import ctranslate2
    from faster_whisper.utils import download_model
    from huggingface_hub.errors import LocalEntryNotFoundError

    model = os.getenv("CONTENT_MILL_WHISPER_MODEL", "small")
    try:
        path = (
            model
            if Path(model).is_dir()
            else download_model(model, local_files_only=True)
        )
    except LocalEntryNotFoundError:
        return "not_cached"
    return result(ctranslate2.contains_model(path))


def active_probes(models: dict, selected: str, polza_montage: bool) -> list[ModelProbe]:
    probes = [
        ModelProbe(
            selected or "HTTP API",
            "text_timing" if selected == AstraCli.model else "script",
            partial(text_access, models.get(selected)),
        )
    ]
    # Astra also aligns narration independently of the selected montage model.
    if selected != AstraCli.model:
        probes.append(
            ModelProbe(
                AstraCli.model,
                "timing",
                partial(text_access, models.get(AstraCli.model)),
            )
        )
    if polza_montage:
        probes.append(
            ModelProbe(PolzaOpus.model, "montage", partial(polza, PolzaOpus.model))
        )
    frame_model = PolzaNanoBanana21.model
    return [
        *probes,
        ModelProbe(frame_model, "image", partial(polza, frame_model)),
        ModelProbe(
            HeyGenVideo.model,
            "video",
            partial(
                heygen,
                "models/videos",
                {"model": HeyGenVideo.model, "mode": "image_to_video"},
                "prompt",
            ),
        ),
        ModelProbe(
            HeyGenAvatar6.model,
            "avatar",
            partial(heygen, "models/avatars", {"model": HeyGenAvatar6.model}, "audio"),
        ),
        ModelProbe(
            HeyGenLipSync.model,
            "lipsync",
            partial(heygen, "lipsyncs", {"mode": "precision"}, "video"),
        ),
        ModelProbe("eleven_multilingual_v2", "voice", elevenlabs),
        ModelProbe("Whisper", "subtitles", whisper),
    ]
