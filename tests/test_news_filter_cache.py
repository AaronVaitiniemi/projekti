from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from live.news_filter import NewsConfig, NewsFilter
from live.news_provider import NewsProvider


def test_news_filter_blocks_usd_pairs(tmp_path: Path) -> None:
    now = datetime(2026, 2, 16, 12, 0, tzinfo=timezone.utc)
    cache_path = tmp_path / "news_cache.json"
    payload = {
        "updated_at": now.isoformat(),
        "events": [
            {
                "time_utc": (now + timedelta(seconds=60)).isoformat(),
                "currency": "USD",
                "impact": "high",
                "title": "FOMC Statement",
            }
        ],
    }
    cache_path.write_text(json.dumps(payload), encoding="utf-8")

    cfg = NewsConfig(
        enabled=True,
        block_minutes_before=2,
        block_minutes_after=2,
        high_impact_only=True,
        cache_path=str(cache_path),
    )
    provider = NewsProvider(cache_path)
    news_filter = NewsFilter(cfg, provider)

    blocked, reason = news_filter.is_news_blocked(now, "GBPUSD", "challenge")
    assert blocked is True
    assert "news_blocked:USD" in reason

    blocked, _ = news_filter.is_news_blocked(now, "EURJPY", "challenge")
    assert blocked is False
