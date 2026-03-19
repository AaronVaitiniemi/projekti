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


def test_atr_fallback_intraday() -> None:
    bars = [
        _bar(datetime(2026, 2, 15, 0, 0, tzinfo=timezone.utc), 1.0, 1.1, 0.9, 1.05),
        _bar(datetime(2026, 2, 15, 0, 5, tzinfo=timezone.utc), 1.05, 1.12, 1.0, 1.08),
        _bar(datetime(2026, 2, 15, 5, 0, tzinfo=timezone.utc), 1.08, 1.15, 1.02, 1.12),
        _bar(datetime(2026, 2, 15, 8, 0, tzinfo=timezone.utc), 1.12, 1.2, 1.1, 1.15),
    ]

    context = build_day_context(
        bars,
        trade_date=datetime(2026, 2, 15, tzinfo=timezone.utc).date(),
        pip_size=0.0001,
        atr_lookback_days=14,
    )
    assert context is not None
    assert context.daily_state["atr_pips"] is not None
    assert context.daily_state["atr_pips"] > 0.0
