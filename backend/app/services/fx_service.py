"""Live market FX rate fetcher using open.er-api.com (no API key required).

Results are cached in-memory per (base, quote) pair for 1 hour to minimize
external requests while keeping quotations aligned with current market rates.
"""

from __future__ import annotations

import logging
import time
from decimal import Decimal

import httpx

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 300  # 5 minutes for near real-time international trade rates
_cache: dict[str, tuple[float, dict[str, Decimal]]] = {}


def fetch_live_fx_rate(from_currency: str, to_currency: str, *, timeout: float = 5.0) -> Decimal | None:
    """Return the current market conversion rate from `from_currency` to `to_currency`.

    Returns `None` on network error, timeout, or unsupported currency so callers
    can fail safely or fall back to stored database rates.
    """
    base = from_currency.upper().strip()
    quote = to_currency.upper().strip()
    if base == quote:
        return Decimal("1.000000")

    now = time.monotonic()
    cached = _cache.get(base)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1].get(quote)

    url = f"https://open.er-api.com/v6/latest/{base}"
    try:
        resp = httpx.get(url, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("result") != "success":
            logger.warning("FX API returned non-success result for %s: %s", base, payload.get("error-type"))
            return None
        raw_rates = payload.get("rates") or {}
        rates = {str(k).upper(): Decimal(str(v)) for k, v in raw_rates.items() if v}
        _cache[base] = (now, rates)
        return rates.get(quote)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch live FX rate %s->%s: %s", base, quote, exc)
        return None
