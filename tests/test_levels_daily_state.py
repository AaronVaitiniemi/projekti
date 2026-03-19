from __future__ import annotations

from datetime import datetime, timezone

from live.levels_daily_state import build_day_context
from src.trading_types import BarRecord


def _bar(ts: datetime, o: float, h: float, l: float, c: float) -> BarRecord:
    return BarRecord(
        timestamp=ts,
        open=o,
        high=h,
        low=l,
        close=c,
        tick_volume=0.0,
        volume=0.0,
        spread=0.0,
    )


def test_build_day_context_levels() -> None:
    bars = [
        _bar(datetime(2026, 2, 14, 0, 0, tzinfo=timezone.utc), 1.0, 1.2, 0.9, 1.1),
        _bar(datetime(2026, 2, 14, 5, 0, tzinfo=timezone.utc), 1.1, 1.25, 1.0, 1.2),
        _bar(datetime(2026, 2, 14, 8, 0, tzinfo=timezone.utc), 1.2, 1.3, 1.1, 1.25),
        _bar(datetime(2026, 2, 15, 0, 0, tzinfo=timezone.utc), 1.25, 1.35, 1.2, 1.3),
        _bar(datetime(2026, 2, 15, 5, 0, tzinfo=timezone.utc), 1.3, 1.4, 1.25, 1.35),
        _bar(datetime(2026, 2, 15, 8, 0, tzinfo=timezone.utc), 1.35, 1.45, 1.3, 1.4),
    ]

    context = build_day_context(
        bars,
        trade_date=datetime(2026, 2, 15, tzinfo=timezone.utc).date(),
        pip_size=0.0001,
        atr_lookback_days=1,
    )
    assert context is not None
    assert "AS_high" in context.levels
    assert "AS_low" in context.levels
    assert context.daily_state["realized_r"] == 0.0
