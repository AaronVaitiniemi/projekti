"""Risk and sizing utilities for live trading."""

from __future__ import annotations

import logging
from dataclasses import dataclass


def pip_size_for_symbol(symbol: str) -> float:
    return 0.01 if symbol.upper().endswith("JPY") else 0.0001


@dataclass(frozen=True)
class LotSizingResult:
    lots: float
    risk_capital: float
    sl_pips: float
    pip_value_per_lot: float
    raw_lots: float
    tick_value: float
    tick_size: float
    volume_step: float


class RiskCalculator:
    def __init__(self, symbol_info, tick, risk_fraction: float, pip_size: float) -> None:
        self._symbol_info = symbol_info
        self._tick = tick
        self._risk_fraction = float(risk_fraction)
        self._pip_size = float(pip_size)

    def pip_value_per_lot(self, symbol: str | None = None) -> float:
        pip_size = self._pip_size
        if symbol:
            pip_size = pip_size_for_symbol(symbol)
        if self._symbol_info is None:
            return 0.0
        tick_value = float(getattr(self._symbol_info, "trade_tick_value", 0.0) or 0.0)
        tick_size = float(getattr(self._symbol_info, "trade_tick_size", 0.0) or 0.0)
        if tick_value > 0 and tick_size > 0:
            value_per_price_unit = tick_value / tick_size
            return value_per_price_unit * pip_size
        contract_size = float(getattr(self._symbol_info, "trade_contract_size", 0.0) or 0.0)
        if contract_size > 0:
            logging.getLogger("tb1.live").info(
                "Pip value fallback used: contract_size=%s pip_size=%s", contract_size, pip_size
            )
            return contract_size * pip_size
        return 0.0

    def compute_lots(
        self,
        equity: float,
        entry: float,
        sl: float,
        symbol: str | None = None,
        side: str | None = None,
    ) -> LotSizingResult | None:
        pip_size = self._pip_size
        if symbol:
            pip_size = pip_size_for_symbol(symbol)
        sl_dist = abs(entry - sl)
        if sl_dist <= 0:
            return None
        sl_pips = sl_dist / pip_size
        if sl_pips < 1.0:
            return None

        pip_value = self.pip_value_per_lot(symbol)
        if pip_value <= 0:
            return None

        risk_capital = equity * self._risk_fraction
        raw_lots = risk_capital / (sl_pips * pip_value)
        min_lot = float(getattr(self._symbol_info, "volume_min", 0.0) or 0.0)
        max_lot = float(getattr(self._symbol_info, "volume_max", 0.0) or 0.0)
        step = float(getattr(self._symbol_info, "volume_step", 0.0) or 0.0)
        if step <= 0:
            return None

        rounded = (raw_lots // step) * step
        if max_lot > 0:
            rounded = min(rounded, max_lot)
        if rounded < min_lot or rounded <= 0:
            return None

        return LotSizingResult(
            lots=float(rounded),
            risk_capital=risk_capital,
            sl_pips=sl_pips,
            pip_value_per_lot=pip_value,
            raw_lots=raw_lots,
            tick_value=float(getattr(self._symbol_info, "trade_tick_value", 0.0) or 0.0),
            tick_size=float(getattr(self._symbol_info, "trade_tick_size", 0.0) or 0.0),
            volume_step=step,
        )
