"""Data feed utilities for live trading."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from src.trading_types import BarRecord

from live.mt5_bridge import Mt5Bridge, timeframe_from_str


@dataclass(frozen=True)
class FeedStatus:
    connected: bool
    last_bar_time: datetime | None


def _field(row, name: str, default: float) -> float:
    return float(row[name]) if name in row.dtype.names else float(default)


class Mt5DataFeed:
    def __init__(self, bridge: Mt5Bridge) -> None:
        self._bridge = bridge

    @property
    def name(self) -> str:
        return "mt5-feed"

    def status(self) -> FeedStatus:
        return FeedStatus(connected=self._bridge.ensure_connected(), last_bar_time=None)

    def fetch_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[BarRecord]:
        if not self._bridge.ensure_connected():
            return []
        tf = timeframe_from_str(timeframe)
        tf_minutes = {
            "M1": 1, "M2": 2, "M3": 3, "M4": 4, "M5": 5, "M10": 10, "M15": 15, "M30": 30,
            "H1": 60, "H2": 120, "H4": 240, "D1": 1440
        }[timeframe]

        # how many bars to fetch to cover the window (add buffer)
        window_minutes = int((end - start).total_seconds() / 60)
        count = max(500, int(window_minutes / tf_minutes) + 200)  # +200 buffer

        rates = self._bridge.copy_rates_from_pos(symbol, tf, 0, count)
        if rates is None:
            return []
        bars: list[BarRecord] = []
        for row in rates:
            ts = datetime.fromtimestamp(int(row["time"]), tz=timezone.utc)
            if ts < start or ts > end:
                continue
            bars.append(
                BarRecord(
                    timestamp=ts,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    tick_volume=_field(row, "tick_volume", 0.0),
                    volume=_field(row, "real_volume", 0.0),
                    spread=_field(row, "spread", 0.0),
                )
            )
        bars.sort(key=lambda b: b.timestamp)
        return bars

    def latest_tick_spread_pips(self, symbol: str, pip_size: float) -> float | None:
        if not self._bridge.ensure_connected():
            return None
        tick = self._bridge.symbol_info_tick(symbol)
        if not tick:
            return None
        spread = float(tick.ask) - float(tick.bid)
        if pip_size <= 0:
            return None
        return spread / pip_size
