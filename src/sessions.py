from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time
from typing import Sequence

from .trading_types import BarRecord

PIP_VALUE = 0.0001


@dataclass(frozen=True)
class SessionWindow:
    name: str
    start: time
    end: time

    def contains(self, candidate: time) -> bool:
        if self.start <= self.end:
            return self.start <= candidate < self.end
        return candidate >= self.start or candidate < self.end


ASIAN_SESSION = SessionWindow("Asia", time(hour=0), time(hour=6))
LONDON_SESSION = SessionWindow("London", time(hour=7), time(hour=10))

TRADE_WINDOW = SessionWindow("TradeWindow", time(hour=8), time(hour=10))
LONDON_RANGE_SESSION = SessionWindow("LondonRange", time(hour=8), time(hour=11))
NY_SESSION = SessionWindow("NY", time(hour=13), time(hour=16))

@dataclass(frozen=True)
class SessionSummary:
    date: date
    window: SessionWindow
    candle_count: int
    high: float
    low: float

    @property
    def range(self) -> float:
        return self.high - self.low

    @property
    def range_pips(self) -> float:
        return self.range / PIP_VALUE


def candles_in_window(bars: Sequence[BarRecord], window: SessionWindow) -> list[BarRecord]:
    return [bar for bar in bars if window.contains(bar.timestamp.time())]


def summarize_session(
    trade_date: date, bars: Sequence[BarRecord], window: SessionWindow
) -> SessionSummary | None:
    window_bars = candles_in_window(bars, window)
    if not window_bars:
        return None

    highs = max(bar.high for bar in window_bars)
    lows = min(bar.low for bar in window_bars)
    return SessionSummary(
        date=trade_date,
        window=window,
        candle_count=len(window_bars),
        high=highs,
        low=lows,
    )
