from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from .trading_types import BarRecord


@dataclass(frozen=True)
class OHLC:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float


def floor_to_hour(ts: datetime) -> datetime:
    """Return timestamp floored to the hour (minute/second/microsecond = 0)."""
    return ts.replace(minute=0, second=0, microsecond=0)


def aggregate_m5_to_h1(bars: list[BarRecord]) -> list[OHLC]:
    """Aggregate M5 bars into H1 OHLC using hour buckets (no lookahead)."""
    if not bars:
        return []
    buckets: dict[datetime, list[BarRecord]] = {}
    for bar in sorted(bars, key=lambda b: b.timestamp):
        hour_ts = floor_to_hour(bar.timestamp)
        buckets.setdefault(hour_ts, []).append(bar)

    out: list[OHLC] = []
    for hour_ts in sorted(buckets.keys()):
        window = buckets[hour_ts]
        open_ = window[0].open
        high = max(b.high for b in window)
        low = min(b.low for b in window)
        close = window[-1].close
        out.append(OHLC(timestamp=hour_ts, open=open_, high=high, low=low, close=close))
    return out


def ema(values: list[float], period: int) -> list[float | None]:
    """Compute EMA; returns None until enough history to seed."""
    if period <= 0:
        raise ValueError("period must be >= 1")
    if not values:
        return []

    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out

    alpha = 2.0 / (period + 1.0)
    seed = sum(values[:period]) / float(period)
    out[period - 1] = seed
    prev = seed
    for i in range(period, len(values)):
        prev = (values[i] - prev) * alpha + prev
        out[i] = prev
    return out


def build_h1_bias_map(
    m5_bars: list[BarRecord],
    ema_period: int,
) -> dict[datetime, tuple[float, float | None]]:
    """Map hour timestamp to (close, EMA) based on H1 aggregated bars."""
    h1_bars = aggregate_m5_to_h1(m5_bars)
    closes = [bar.close for bar in h1_bars]
    ema_values = ema(closes, ema_period)
    return {
        bar.timestamp: (bar.close, ema_values[idx])
        for idx, bar in enumerate(h1_bars)
    }
