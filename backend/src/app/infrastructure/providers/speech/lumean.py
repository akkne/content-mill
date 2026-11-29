from datetime import UTC, datetime
from decimal import Decimal
from time import monotonic
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError

from app.application.videos.production import ProductionError
from app.application.voices.catalog import (
    CatalogError,
    CatalogVoice,
    VoiceCatalog,
    VoicePage,
)
from app.application.voices.speech import SpeechProvider, SpeechResult
from app.domain.voice import (
    DEFAULT_DELIVERY,
    DEFAULT_SPEED,
    DEFAULT_STYLE,
    VoiceDelivery,
)
from app.infrastructure.providers.media.media_download import download_result
from app.infrastructure.providers.metering import (
    accept_media,
    begin_media,
    reported_price,
    settle_order,
)

# Applied at order time as well so saved library templates get the current delivery.
VOICE_SETTINGS = {
    "stability": 0.5,
    "similarity_boost": 0.75,
    "style": DEFAULT_STYLE,
    "use_speaker_boost": True,
    "speed": DEFAULT_SPEED,
}


class VoiceItem(BaseModel):
    voice_id: str
    name: str | None = None
    description: str | None = None
    language: str | None = None
    languages: list[str] | None = None
    gender: str | None = None
    preview_url: str | None = None


class CataloguePage(BaseModel):
    items: list[VoiceItem]
    has_more: bool


class LumeanElevenLabs(VoiceCatalog, SpeechProvider):
    def __init__(self, key: str, client: httpx.Client):
        self.key = key
        self.client = client
        self._rate_expires = 0.0
        self._usd_quote: dict[str, str] = {}

    def _request(self, method: str, path: str, **kwargs) -> dict:
        if not self.key:
            raise CatalogError(
                503, "Lumean не подключён. Добавьте LUMEAN_API_KEY на сервере."
            )
        try:
            response = self.client.request(
                method,
                "https://api.lumean.app/api/public/" + path,
                headers={
                    "X-API-KEY": self.key,
                    "Accept": "application/json",
                    "X-Display-Currency": "USD",
                },
                **kwargs,
            )
            errors = {
                401: (503, "Проверьте ключ Lumean."),
                403: (503, "Недостаточно прав ключа Lumean."),
                402: (402, "Недостаточно средств или квоты Lumean."),
                404: (404, "Ресурс недоступен в Lumean."),
                422: (
                    422,
                    "Lumean отклонил параметры запроса. Проверьте голос и текст.",
                ),
                429: (429, "Достигнут лимит Lumean. Повторите позже."),
            }
            if response.status_code in errors:
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as upstream:
                    raise CatalogError(*errors[response.status_code]) from upstream
            response.raise_for_status()
            body = response.json()
            if (
                not isinstance(body, dict)
                or body.get("success") is not True
                or not isinstance(body.get("data"), dict)
            ):
                raise ValueError
            return body["data"]
        except (ValueError, httpx.HTTPError) as error:
            raise CatalogError(502, "Не удалось получить ответ Lumean.") from error

    def search(
        self, query: str, exact: bool, language: str, gender: str, cursor: str
    ) -> VoicePage:
        if cursor and (
            not cursor.isascii()
            or not cursor.isdigit()
            or len(cursor) > 9
            or int(cursor) < 1
        ):
            raise CatalogError(422, "Некорректная страница каталога.")
        if exact and not query:
            return VoicePage([], None)
        if len(language) > 32 or (exact and len(query) > 128):
            raise CatalogError(422, "Слишком длинный язык или ID голоса.")
        page = int(cursor or 1)
        params = {"provider": "elevenlabs", "page": str(page), "per_page": "20"}
        for key, value in (
            ("voice_id" if exact else "search", query),
            ("language", language),
            ("gender", gender),
        ):
            if value:
                params[key] = value
        try:
            data = CataloguePage.model_validate(
                self._request("GET", "voices", params=params)
            )
        except ValidationError as error:
            raise CatalogError(502, "Некорректный ответ каталога Lumean.") from error
        items = [
            CatalogVoice(
                v.voice_id,
                v.name or v.voice_id,
                v.description or "",
                list(dict.fromkeys(filter(None, [v.language, *(v.languages or [])]))),
                v.gender if v.gender in ("male", "female") else None,
                v.preview_url
                if v.preview_url and v.preview_url.startswith("https://")
                else None,
            )
            for v in data.items
            if not exact or v.voice_id == query
        ]
        return VoicePage(items, str(page + 1) if data.has_more and not exact else None)

    def _create(self, path: str, payload: dict) -> UUID:
        data = self._request("POST", path, json=payload)
        try:
            return UUID(str(data["id"]))
        except (KeyError, ValueError) as error:
            raise CatalogError(502, "Lumean не вернул идентификатор.") from error

    def template(self, voice: str, model: str = "eleven_multilingual_v2") -> UUID:
        return self._create(
            "templates",
            {
                "name": f"Content Mill {voice}",
                "service_key": "elevenlabs",
                "config": {
                    "tts_settings": {
                        "mode": "mode_v1",
                        "model_id": model,
                        "voice_id": voice,
                        "advanced_voice_settings": True,
                        "voice_settings": VOICE_SETTINGS,
                    }
                },
            },
        )

    def submit(
        self,
        template: UUID,
        voice: str,
        text: str,
        request: UUID,
        delivery: VoiceDelivery = DEFAULT_DELIVERY,
    ) -> UUID:
        return self._submit_order(
            template, voice, text, request, delivery, "eleven_multilingual_v2"
        )

    def _submit_order(self, template, voice, text, request, delivery, model):
        charge = begin_media("lumean", model, "characters", len(text))
        order = self._create(
            "orders",
            {
                "template_id": str(template),
                "input_text": text,
                "name": str(request),
                "config_override": {
                    "tts_settings": {
                        "voice_id": voice,
                        "advanced_voice_settings": True,
                        "voice_settings": {
                            **VOICE_SETTINGS,
                            "speed": delivery.speed,
                            "style": delivery.style,
                        },
                    }
                },
            },
        )

        accept_media(charge, model, order, len(text), reconcile=True)
        return order

    def usd_quote(self) -> dict[str, str]:
        now = monotonic()
        if now < self._rate_expires:
            return self._usd_quote
        try:
            catalog = self._request("GET", "ai/models")
        except CatalogError:
            catalog = {}
        display = catalog.get("display_currency") or {}
        quotes = []
        if (
            display.get("code") == "USD"
            and display.get("available") is True
            and (catalog.get("asset") or {}).get("code") == "LUMC"
        ):
            for model in catalog.get("models", []):
                for band in (model.get("price") or {}).values():
                    lumcoin = reported_price(band.get("per_mtok_formatted"), "LMC")
                    usd = reported_price(band.get("per_mtok_display"), "USD")
                    if lumcoin and usd and lumcoin.amount and usd.amount:
                        quotes.append((lumcoin.amount, usd.amount))
        snapshot = {}
        if quotes:
            # The largest price has the smallest relative display-rounding error.
            lumcoin, usd = max(quotes)
            rate = (usd / lumcoin).quantize(Decimal("0.000000001"))
            if rate > 0:
                snapshot = {
                    "usd_per_lumcoin": str(rate),
                    "usd_rate_at": datetime.now(UTC).isoformat(),
                }
        self._usd_quote = snapshot
        self._rate_expires = now + (300 if snapshot else 60)
        return snapshot

    def order_receipt(self, order: UUID) -> dict:
        data = self._request("GET", f"orders/{order}")
        actual = (
            reported_price(data.get("price_formatted"), "LMC")
            if data.get("status") in {"completed", "result_delivered"}
            else None
        )
        status = data.get("status")
        uncertain = status in {
            "partially_completed",
            "cancelled",
            "compensated",
            "failed",
        }
        terminal = status in {
            "completed",
            "result_delivered",
            "cancelled",
            "compensated",
            "failed",
        }
        counters = {
            key: data[key]
            for key in ("total_tokens", "tokens_from_quota", "tokens_from_payg")
            if type(data.get(key)) is int
        }
        settle_order(
            "lumean",
            order,
            actual,
            uncertain=uncertain,
            terminal=terminal,
            usage=counters,
            usage_defaults=self.usd_quote() if actual is not None else None,
        )
        return data

    def result(self, order: UUID) -> SpeechResult:
        data = self.order_receipt(order)
        if data.get("files_expired"):
            return SpeechResult("expired")
        status = data.get("status")
        if status in ("partially_completed", "failed", "cancelled", "compensated"):
            return SpeechResult("failed")
        if not isinstance(status, str):
            raise CatalogError(502, "В ответе Lumean отсутствует статус.")
        if status not in ("completed", "result_delivered"):
            return SpeechResult("processing")
        files = (
            (data.get("result") or {}).get("files")
            if isinstance(data.get("result"), dict)
            else None
        )
        if not isinstance(files, list) or not files or not isinstance(files[0], str):
            raise CatalogError(502, "Lumean не вернул итоговую дорожку.")
        url = self._request(
            "POST", "storage/url", json={"path": files[0], "download": False}
        ).get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise CatalogError(502, "Lumean не вернул ссылку на аудио.")
        return SpeechResult("completed", url)

    def submit_line(self, voice: dict, text: str, request: UUID) -> str:
        external = voice["elevenlabs_voice_id"]
        template = self.template(external, voice["model_id"])
        delivery = VoiceDelivery(
            voice.get("speed", DEFAULT_SPEED), voice.get("style", DEFAULT_STYLE)
        )
        return str(
            self._submit_order(
                template, external, text, request, delivery, voice["model_id"]
            )
        )

    def collect_line(self, operation: str) -> bytes | None:
        result = self.result(UUID(operation))
        if result.status == "processing":
            return None
        if not result.url:
            raise ProductionError(
                "speech_failed",
                reason="expired" if result.status == "expired" else "speech_failed",
            )
        return download_result(result.url, 16 * 1024 * 1024)
