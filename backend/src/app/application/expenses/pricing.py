"""Retail price estimates in the provider's currency, verified 2026-11-29."""

import json
import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Price:
    amount: Decimal
    currency: str


@dataclass(frozen=True)
class TokenRates:
    currency: str
    input: Decimal
    output: Decimal
    cached: Decimal
    cache_write: Decimal | None = None
    long_cache_write: Decimal | None = None


# Standard processing, per one million tokens.
# https://developers.openai.com/api/docs/pricing
# https://platform.claude.com/docs/en/about-claude/pricing
# https://polza.ai/api/v1/models (top_provider.pricing)
TOKEN_RATES = {
    "gpt-6.2-astra": TokenRates(
        "USD", Decimal(8), Decimal(40), Decimal("0.4"), Decimal(10), Decimal(20)
    ),
    "gpt-6.2-sol": TokenRates(
        "USD", Decimal(2), Decimal(10), Decimal("0.1"), Decimal("2.5"), Decimal(5)
    ),
    "gpt-5.3-codex": TokenRates("USD", Decimal("1.75"), Decimal(14), Decimal("0.175")),
    "claude-sonnet-4-6": TokenRates(
        "USD", Decimal(3), Decimal(15), Decimal("0.3"), Decimal("3.75"), Decimal(6)
    ),
    "anthropic/claude-opus-5.5": TokenRates(
        "RUB",
        Decimal("381.401424"),
        Decimal("1907.00712"),
        Decimal("19.0700712"),
        Decimal("476.75178"),
    ),
}


def token_cost(
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
    cached_input_tokens: int = 0,
    *,
    cache_write_tokens: int = 0,
    long_cache_write_tokens: int = 0,
    request_input_tokens: int | None = None,
) -> Price | None:
    """Input includes all cache buckets. Output includes reasoning tokens.

    Per-request context determines the long-context premium. For CLI summaries
    spanning multiple requests, pass 0 as request_input_tokens to estimate at
    the standard short-context rate when per-request counts are unavailable.
    """
    model = model.removeprefix("codex:").removeprefix("claude:")
    rates = TOKEN_RATES.get(model)
    counts = (
        input_tokens,
        output_tokens,
        cached_input_tokens,
        cache_write_tokens,
        long_cache_write_tokens,
    )
    if rates is None or any(type(n) is not int or n < 0 for n in counts):
        return None
    uncached = (
        input_tokens
        - cached_input_tokens
        - cache_write_tokens
        - long_cache_write_tokens
    )
    if uncached < 0:
        return None
    if cache_write_tokens and rates.cache_write is None:
        return None
    if long_cache_write_tokens and rates.long_cache_write is None:
        return None
    input_cost = (
        uncached * rates.input
        + cached_input_tokens * rates.cached
        + cache_write_tokens * (rates.cache_write or 0)
        + long_cache_write_tokens * (rates.long_cache_write or 0)
    )
    output_cost = output_tokens * rates.output
    context = request_input_tokens if request_input_tokens is not None else input_tokens
    if model in {"gpt-6.2-astra", "gpt-6.2-sol"} and context > 272_000:
        input_cost *= 2
        output_cost *= Decimal("1.5")
    return Price((input_cost + output_cost) / 1_000_000, rates.currency)


# Prices match the resolution, sound and generation modes used by our adapters.
# https://www.heygen.com/blog/ai-video-generator-pricing
# https://help.heygen.com/en/articles/10060327-heygen-api-pricing-credits-explained
# https://fal.ai/models/fal-ai/veo3.1/fast/image-to-video
# https://polza.ai/api/v1/models
MEDIA_RATES = {
    # Per generated second.
    "heygen-avatar-6-turbo": Price(Decimal("0.05"), "USD"),
    "heygen-video-1": Price(Decimal("0.018"), "USD"),  # 768p, 10s, image to video
    "heygen-lipsync-precision": Price(Decimal("0.029"), "USD"),  # custom audio
    "fal-ai/veo3.1/fast/image-to-video": Price(Decimal("0.15"), "USD"),
    # Per completed operation.
    "google/gemini-nano-banana-2.1": Price(Decimal(3), "RUB"),  # 1K
    "google/veo3_fast": Price(Decimal(45), "RUB"),
    "kling/v2.6": Price(Decimal(165), "RUB"),  # 10s with sound
}


def media_cost(model: str, quantity: Decimal | int = 1) -> Price | None:
    """Multiply billable seconds, operations or Lumean characters by their rate."""
    rate = MEDIA_RATES.get(model)
    if model == "eleven_multilingual_v2":
        # Character pricing depends on the channel and purchased allowance.
        configured = os.getenv("CONTENT_MILL_LUMEAN_PRICE_PER_CHARACTER_JSON")
        if configured:
            try:
                entry = json.loads(configured, parse_float=Decimal)
                amount = Decimal(str(entry["amount"]))
                if (
                    not amount.is_finite()
                    or amount < 0
                    or entry["currency"] not in ("RUB", "USD")
                ):
                    return None
                rate = Price(amount, entry["currency"])
            except (ValueError, TypeError, KeyError, InvalidOperation):
                return None
    if rate is None or quantity is None:
        return None
    units = Decimal(str(quantity))
    if not units.is_finite() or units < 0:
        return None
    return Price(units * rate.amount, rate.currency)
