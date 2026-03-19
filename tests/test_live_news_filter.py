from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from live.news_filter import NewsConfig, NewsFilter
from live.news_provider import NewsProvider


def _write_cache(path: Path, now: datetime, events: list[dict]) -> None:
    payload = {"updated_at": now.isoformat(), "events": events}
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_cache_loading(tmp_path: Path) -> None:
    now = datetime(2026, 2, 16, 12, 0, tzinfo=timezone.utc)
    cache_path = tmp_path / "news_cache.json"
    _write_cache(
        cache_path,
        now,
        [
            {
                "time_utc": now.isoformat(),
                "currency": "USD",
                "impact": "high",
                "title": "CPI",
            }
        ],
    )
    provider = NewsProvider(cache_path)
    cache = provider.load_cache()
    assert cache is not None
    assert len(cache.events) == 1
    assert cache.events[0].currency == "USD"


def test_news_blocking_window(tmp_path: Path) -> None:
    now = datetime(2026, 2, 16, 12, 0, tzinfo=timezone.utc)
    cache_path = tmp_path / "news_cache.json"
    _write_cache(
        cache_path,
        now,
        [
            {
                "time_utc": (now + timedelta(seconds=60)).isoformat(),
                "currency": "USD",
                "impact": "high",
                "title": "FOMC",
            }
        ],
    )
    cfg = NewsConfig(True, 2, 2, True, str(cache_path))
    provider = NewsProvider(cache_path)
    news_filter = NewsFilter(cfg, provider)

    blocked, reason = news_filter.is_news_blocked(now, "GBPUSD", "challenge")
    assert blocked is True
    assert reason.startswith("news_blocked:USD")

    blocked, reason = news_filter.is_news_blocked(now, "USDJPY", "challenge")
    assert blocked is True
    assert reason.startswith("news_blocked:USD")

    blocked, reason = news_filter.is_news_blocked(now, "EURJPY", "challenge")
    assert blocked is False
    assert reason == "news_ok"


def test_news_not_blocking_outside_window(tmp_path: Path) -> None:
    now = datetime(2026, 2, 16, 12, 0, tzinfo=timezone.utc)
    cache_path = tmp_path / "news_cache.json"
    _write_cache(
        cache_path,
        now,
        [
            {
                "time_utc": (now + timedelta(minutes=10)).isoformat(),
                "currency": "USD",
                "impact": "high",
                "title": "Retail Sales",
            }
        ],
    )
    cfg = NewsConfig(True, 2, 2, True, str(cache_path))
    provider = NewsProvider(cache_path)
    news_filter = NewsFilter(cfg, provider)

    blocked, reason = news_filter.is_news_blocked(now, "GBPUSD", "challenge")
    assert blocked is False
    assert reason == "news_ok"


def test_fail_closed_without_cache(tmp_path: Path) -> None:
    cache_path = tmp_path / "missing_cache.json"
    cfg = NewsConfig(True, 2, 2, True, str(cache_path))
    provider = NewsProvider(cache_path)
    news_filter = NewsFilter(cfg, provider)

    blocked, reason = news_filter.is_news_blocked(datetime.now(tz=timezone.utc), "GBPUSD", "challenge")
    assert blocked is True
    assert reason == "news_cache_missing_or_stale_fail_closed"
