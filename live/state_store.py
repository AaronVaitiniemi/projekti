"""Persistent state storage for live trading."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class LiveState:
    initial_balance: float | None = None
    day_start_balance: float | None = None
    day_start_equity: float | None = None
    day_key: str | None = None
    traded_symbols: dict[str, str] | None = None
    traded_today_by_symbol: dict[str, str] | None = None
    last_trade_time: str | None = None
    last_decision: dict[str, Any] | None = None
    last_order: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "initial_balance": self.initial_balance,
            "day_start_balance": self.day_start_balance,
            "day_start_equity": self.day_start_equity,
            "day_key": self.day_key,
            "traded_symbols": self.traded_symbols or {},
            "traded_today_by_symbol": self.traded_today_by_symbol or {},
            "last_trade_time": self.last_trade_time,
            "last_decision": self.last_decision,
            "last_order": self.last_order,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "LiveState":
        return cls(
            initial_balance=_safe_float(payload.get("initial_balance")),
            day_start_balance=_safe_float(payload.get("day_start_balance")),
            day_start_equity=_safe_float(payload.get("day_start_equity")),
            day_key=payload.get("day_key"),
            traded_symbols=dict(payload.get("traded_symbols") or {}),
            traded_today_by_symbol=dict(payload.get("traded_today_by_symbol") or {}),
            last_trade_time=payload.get("last_trade_time"),
            last_decision=payload.get("last_decision"),
            last_order=payload.get("last_order"),
        )

    def mark_trade(self, symbol: str, ts: datetime) -> None:
        traded = self.traded_symbols or {}
        traded[symbol] = ts.isoformat()
        self.traded_symbols = traded
        traded_today = self.traded_today_by_symbol or {}
        traded_today[symbol] = ts.isoformat()
        self.traded_today_by_symbol = traded_today
        self.last_trade_time = ts.isoformat()


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@dataclass
class JsonStateStore:
    path: Path

    def load(self) -> LiveState:
        if not self.path.exists():
            return LiveState()
        payload = json.loads(self.path.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict):
            return LiveState()
        return LiveState.from_dict(payload)

    def save(self, state: LiveState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(state.to_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        tmp_path.replace(self.path)
