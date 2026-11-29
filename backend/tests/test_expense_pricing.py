from decimal import Decimal

import pytest
from app.application.expenses.pricing import Price, media_cost, token_cost


def test_codex_cached_input_and_reasoning_are_counted_once():
    assert token_cost("codex:gpt-6.2-astra", 100_000, 10_000, 80_000) == Price(
        Decimal("0.592"), "USD"
    )


def test_long_context_is_per_request():
    assert token_cost("gpt-6.2-sol", 300_000, 100_000, 100_000) == Price(
        Decimal("2.32"), "USD"
    )
    assert token_cost(
        "gpt-6.2-sol", 300_000, 100_000, 100_000, request_input_tokens=0
    ) == Price(Decimal("1.41"), "USD")


def test_cache_write_tiers_and_polza_currency():
    assert token_cost(
        "claude:claude-sonnet-4-6",
        100_000,
        1_000,
        20_000,
        cache_write_tokens=20_000,
        long_cache_write_tokens=10_000,
    ) == Price(Decimal("0.306"), "USD")
    assert token_cost("anthropic/claude-opus-5.5", 1000, 100) == Price(
        Decimal("0.572102136"), "RUB"
    )


@pytest.mark.parametrize("counts", [(None, 100, 0), (10, 10, 11), (-1, 0, 0)])
def test_incomplete_or_impossible_usage(counts):
    assert token_cost("gpt-6.2-astra", *counts) is None


def test_unpriced_and_free_are_distinct():
    assert token_cost("future-model", 100, 2) is None
    assert token_cost("gpt-5.3-codex", 0, 0) == Price(Decimal(0), "USD")
    assert media_cost("future-model", 1) is None
    assert media_cost("heygen-video-1", 10) == Price(Decimal("0.18"), "USD")
    assert media_cost("heygen-avatar-6-turbo", Decimal("1.25")) == Price(
        Decimal("0.0625"), "USD"
    )
    assert media_cost("kling/v2.6", 1) == Price(Decimal(165), "RUB")


def test_lumean_uses_account_tariff(monkeypatch):
    key = "CONTENT_MILL_LUMEAN_PRICE_PER_CHARACTER_JSON"
    monkeypatch.delenv(key, raising=False)
    assert media_cost("eleven_multilingual_v2", 15) is None
    monkeypatch.setenv(key, '{"currency":"RUB","amount":"0.011"}')
    assert media_cost("eleven_multilingual_v2", 15) == Price(Decimal("0.165"), "RUB")
    monkeypatch.setenv(key, '{"currency":"RUB","amount":"NaN"}')
    assert media_cost("eleven_multilingual_v2", 15) is None


def test_lumean_usd_quote_uses_provider_display_prices():
    import httpx
    from app.infrastructure.providers.speech.lumean import LumeanElevenLabs

    def catalog(request):
        assert request.headers["X-Display-Currency"] == "USD"
        return httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "asset": {"code": "LUMC"},
                    "display_currency": {"code": "USD", "available": True},
                    "models": [
                        {
                            "price": {
                                "input": {
                                    "per_mtok_formatted": 0.00001,
                                    "per_mtok_display": 0.000001,
                                },
                                "output": {
                                    "per_mtok_formatted": 309.3935775,
                                    "per_mtok_display": 37.665574,
                                },
                            }
                        }
                    ],
                },
            },
        )

    with httpx.Client(transport=httpx.MockTransport(catalog)) as client:
        adapter = LumeanElevenLabs("test", client)
        quote = adapter.usd_quote()
        assert quote["usd_per_lumcoin"] == "0.121740000"
        assert adapter.usd_quote() == quote
