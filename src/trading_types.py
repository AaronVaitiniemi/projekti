from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class BarRecord:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    tick_volume: float
    volume: float
    spread: float

    @property
    def day(self) -> date:
        return self.timestamp.date()


@dataclass(frozen=True)
class Trade:
    direction: str
    entry_time: datetime
    entry_price: float
    stop_price: float | None
    target_price: float | None
    meta: dict[str, float | int]
