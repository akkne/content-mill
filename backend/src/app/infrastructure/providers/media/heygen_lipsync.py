import httpx

from app.application.videos.production import ProductionError
from app.infrastructure.providers.media.heygen_api import HeyGenAPI
from app.infrastructure.providers.media.media_download import download_result
from app.infrastructure.providers.metering import (
    accept_media,
    audio_seconds,
    begin_media,
    settle_media,
)
from app.infrastructure.video.video_failures import provider_cause


class HeyGenLipSync(HeyGenAPI):
    model = "heygen-lipsync-precision"

    def submit(self, video: bytes, audio: bytes, request_id: str) -> str:
        def upload(name, body, fmt):
            if len(body) > 50_000_000:
                raise ProductionError("lipsync_input")
            asset = self.request("POST", "assets", files={"file": (name, body, fmt)})
            return {"type": "asset_id", "asset_id": asset["asset_id"]}

        payload = {
            "mode": "precision",
            "video": upload("scene.mp4", video, "video/mp4"),
            "audio": upload("speech.wav", audio, "audio/wav"),
        }
        seconds = audio_seconds(audio)
        charge = begin_media("heygen", self.model, "seconds", seconds, request_id)
        try:
            order = self.request(
                "POST",
                "lipsyncs",
                json=payload,
                headers={"Idempotency-Key": request_id},
            )["lipsync_id"]
            if not isinstance(order, str) or not order:
                raise ValueError("Missing order ID")
            accept_media(charge, self.model, order, seconds)
            return order
        except httpx.HTTPStatusError as error:
            if error.response.status_code >= 500:
                raise ProductionError("order_unconfirmed") from error
            raise
        except (httpx.RequestError, ValueError, TypeError, KeyError) as error:
            raise ProductionError("order_unconfirmed") from error

    def collect(self, operation: str) -> bytes | None:
        result = self.request("GET", "lipsyncs/" + operation)
        settle_media("heygen", operation, result)
        if result["status"] in (
            "pending",
            "running",
        ):
            return None
        if result["status"] == "failed":
            cause = provider_cause(
                {
                    "code": result.get("failure_code"),
                    "message": result.get("failure_message"),
                }
            )
            raise ProductionError("lipsync_failed", **cause)
        if result["status"] != "completed":
            raise ValueError("Unexpected HeyGen order status")
        return download_result(result["video_url"], 64 * 1024 * 1024)
