import json
import wave
from decimal import Decimal, InvalidOperation
from io import BytesIO

from app.application.expenses.pricing import Price, media_cost, token_cost
from app.infrastructure.database.repositories.expenses import (
    begin_expense,
    finish_expense,
    settle_order,
)


def reported_price(value, currency):
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    if amount.is_finite() and 0 <= amount < 10**16:
        return Price(amount=amount, currency=currency)
    return None


def tokens(key, model, raw, *, anthropic=False, cli=False, actual=None):
    if key is None:
        return
    usage = raw if isinstance(raw, dict) else {}
    fields = {}
    cached = (
        usage.get("cache_read_input_tokens", 0)
        if anthropic
        else usage.get(
            "cached_input_tokens",
            (usage.get("input_tokens_details") or {}).get("cached_tokens", 0),
        )
    )
    written = usage.get("cache_creation_input_tokens", 0)
    long_write = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens", 0)
    counts = (
        usage.get("input_tokens"),
        usage.get("output_tokens"),
        cached,
        written,
        long_write,
    )
    estimate = None
    if all(type(n) is int and n >= 0 for n in counts) and written >= long_write:
        incoming, outgoing = counts[:2]
        if anthropic:
            incoming += cached + written
        fields = {
            "input_tokens": incoming,
            "output_tokens": outgoing,
            "cached_input_tokens": cached,
            "cache_write_tokens": written - long_write,
            "long_cache_write_tokens": long_write,
        }
        if cached + written <= incoming:
            estimate = token_cost(
                model, **fields, request_input_tokens=0 if cli else None
            )
    finish_expense(
        key, price=actual or estimate, reported=actual is not None, usage=fields
    )


def codex_usage(output):
    totals = None
    for line in (output or "").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "turn.completed":
            continue
        usage = event.get("usage")
        if (
            isinstance(usage, dict)
            and {"input_tokens", "output_tokens"} <= usage.keys()
            and all(
                type(usage.get(k, 0)) is int and usage.get(k, 0) >= 0
                for k in ("input_tokens", "output_tokens", "cached_input_tokens")
            )
        ):
            totals = {
                k: (totals or {}).get(k, 0) + usage.get(k, 0)
                for k in ("input_tokens", "output_tokens", "cached_input_tokens")
            }
    return totals


def audio_seconds(audio):
    try:
        with wave.open(BytesIO(audio)) as track:
            return Decimal(track.getnframes()) / track.getframerate()
    except (wave.Error, EOFError, ZeroDivisionError):
        return None


def begin_media(provider, model, unit, quantity, request=None):
    return begin_expense(
        provider,
        model,
        usage={unit: str(quantity)} if quantity is not None else {},
        request=request,
    )


def accept_media(key, model, order, quantity, actual=None, *, reconcile=False):
    if key is not None:
        price = media_cost(model, quantity) if quantity is not None else None
        finish_expense(
            key,
            price=actual or price,
            reported=actual is not None,
            order=order,
            reconcile=reconcile,
        )


def polza_price(data):
    usage = data.get("usage") or {}
    return reported_price(
        usage.get("cost_rub", usage.get("cost", data.get("cost_rub"))), "RUB"
    )


def settle_media(provider, order, data, actual=None):
    settle_order(
        provider,
        order,
        actual,
        uncertain=data.get("status")
        in {"failed", "cancelled", "compensated", "partially_completed"},
    )
