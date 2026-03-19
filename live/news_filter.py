"""News filter gate for live trading."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from live.news_provider import NewsProvider

log = logging.getLogger("tb1.live")


@dataclass(frozen=True)
class NewsConfig:
    enabled: bool
    block_minutes_before: int
    block_minutes_after: int
    high_impact_only: bool
    cache_path: str
    api_key: str | None = None


class NewsFilter:
    def __init__(self, config: NewsConfig, provider: NewsProvider) -> None:
        self._config = config
        self._provider = provider

    def is_news_blocked(self, now_utc: datetime, symbol: str, mode: str) -> tuple[bool, str]:
        if not self._config.enabled:
            return False, "news_disabled"
        cache, fresh = self._provider.ensure_cache(now_utc)
        if cache is None or not fresh:
            log.info("News cache missing or stale for %s (mode=%s).", symbol, mode)
            if mode == "challenge":
                return True, "news_cache_missing_or_stale_fail_closed"
            return True, "news_cache_missing_or_stale"

        currencies = _symbol_currencies(symbol)
        if not currencies:
            return False, "ok"

        before = timedelta(minutes=int(self._config.block_minutes_before))
        after = timedelta(minutes=int(self._config.block_minutes_after))
        window_start = now_utc - before
        window_end = now_utc + after

        for ev in cache.events:
            if ev.currency not in currencies:
                continue
            if self._config.high_impact_only and ev.impact.lower() != "high":
                continue
            if window_start <= ev.time_utc <= window_end:

                title_l = (ev.title or "").lower()

                # Speech filter — ignore generic speeches
                if "speaks" in title_l or "speech" in title_l:
                    important = any(k in title_l for k in [
                        "powell", "fed chair", "fomc",
                        "lagarde", "ecb",
                        "bailey", "boe",
                        "ueda", "boj",
                    ])
                    if not important:
                        continue  # ignore this speech

                reason = f"news_blocked:{ev.currency}:{ev.title}"
                log.info(
                    "News blocked: %s:%s at %s",
                    ev.currency,
                    ev.title,
                    ev.time_utc.isoformat(),
                )
                return True, reason

        log.info("News OK for %s.", symbol)
        return False, "news_ok"


def _symbol_currencies(symbol: str) -> set[str]:
    mapping = {
        "EURUSD": {"EUR", "USD"},
        "GBPUSD": {"GBP", "USD"},
        "USDJPY": {"USD", "JPY"}, 
        "USDCAD": {"USD", "CAD"},
        "EURJPY": {"EUR", "JPY"},
        
        
        
    }
    return mapping.get(symbol.upper(), set())
