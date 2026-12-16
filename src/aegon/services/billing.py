from __future__ import annotations

from datetime import UTC, datetime

from aegon.core.config import Settings
from aegon.schemas.common import PricingRateCard, Usage
from aegon.services.llm import LLMResponse


def is_peak_utc(moment: datetime | None = None) -> bool:
    """DeepSeek Flash peak window in UTC (Chinese public holidays excluded).

    Peak: 01:00-04:00 and 06:00-10:00 UTC, Monday-Friday. The holiday
    exception is not encoded here; it only affects the internal cost estimate,
    never the upstream charge.
    """

    current = (moment or datetime.now(UTC)).astimezone(UTC)
    if current.weekday() >= 5:
        return False
    hour = current.hour
    return 1 <= hour < 4 or 6 <= hour < 10


def build_usage(
    *,
    response: LLMResponse | None,
    settings: Settings,
    at: datetime | None = None,
) -> Usage:
    if response is None:
        return Usage()
    prompt_tokens = max(0, response.prompt_tokens)
    completion_tokens = max(0, response.completion_tokens)
    total_tokens = max(response.total_tokens, prompt_tokens + completion_tokens)
    cache_hit = min(max(0, response.cache_hit_tokens), prompt_tokens)
    cache_miss = max(0, response.cache_miss_tokens or (prompt_tokens - cache_hit))
    if cache_hit + cache_miss < prompt_tokens:
        cache_miss = prompt_tokens - cache_hit

    peak = is_peak_utc(at)
    multiplier = 1.0 if peak else settings.offpeak_multiplier
    cache_hit_rate = settings.price_cache_hit_peak_usd_per_mtok * multiplier
    cache_miss_rate = settings.price_cache_miss_peak_usd_per_mtok * multiplier
    output_rate = settings.price_output_peak_usd_per_mtok * multiplier

    cost = (
        (cache_hit / 1_000_000) * cache_hit_rate
        + (cache_miss / 1_000_000) * cache_miss_rate
        + (completion_tokens / 1_000_000) * output_rate
    )
    return Usage(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cache_hit_tokens=cache_hit,
        cache_miss_tokens=cache_miss,
        reasoning_tokens=max(0, response.reasoning_tokens),
        credits=round(total_tokens / 1_000, 6),
        upstream_cost_usd=round(cost, 8),
        rate_card=PricingRateCard(
            period="peak" if peak else "offpeak",
            cache_hit_usd_per_mtok=cache_hit_rate,
            cache_miss_usd_per_mtok=cache_miss_rate,
            output_usd_per_mtok=output_rate,
        ),
    )
