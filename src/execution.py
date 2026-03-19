from __future__ import annotations

from datetime import datetime
from typing import Sequence

from .pip_utils import pip_size_for_symbol
from .trading_types import BarRecord, Trade


def _round_price(value: float) -> float:
    return round(value, 5)


def _pip_size(cfg: dict) -> float:
    if "PIP_SIZE" in cfg:
        return float(cfg["PIP_SIZE"])
    symbol = str(cfg.get("SYMBOL", "")).upper()
    return pip_size_for_symbol(symbol)


def _half_spread(bar: BarRecord, cfg: dict) -> float:
    spread_add_pips = float(cfg.get("spread_add_pips", 0.0) or 0.0)
    spread_with_add = float(bar.spread or 0.0) + (spread_add_pips * _pip_size(cfg))
    return spread_with_add / 2.0


def _check_long_hits(
    bar: BarRecord,
    stop_price: float | None,
    target_price: float | None,
    half_spread: float,
) -> tuple[str, float] | None:
    bid_low = bar.low - half_spread
    bid_high = bar.high - half_spread
    sl_hit = stop_price is not None and bid_low <= stop_price
    tp_hit = target_price is not None and bid_high >= target_price
    if sl_hit and tp_hit:
        assert stop_price is not None
        return "ambiguous", stop_price
    if sl_hit:
        assert stop_price is not None
        return "sl", stop_price
    if tp_hit:
        assert target_price is not None
        return "tp", target_price
    return None


def _check_short_hits(
    bar: BarRecord,
    stop_price: float | None,
    target_price: float | None,
    half_spread: float,
) -> tuple[str, float] | None:
    ask_high = bar.high + half_spread
    ask_low = bar.low + half_spread
    sl_hit = stop_price is not None and ask_high >= stop_price
    tp_hit = target_price is not None and ask_low <= target_price
    if sl_hit and tp_hit:
        assert stop_price is not None
        return "ambiguous", stop_price
    if sl_hit:
        assert stop_price is not None
        return "sl", stop_price
    if tp_hit:
        assert target_price is not None
        return "tp", target_price
    return None


def simulate_trade(
    trade: Trade,
    candles_after_entry: Sequence[BarRecord],
    cfg: dict,
) -> tuple[datetime | None, float | None, str]:
    for bar in candles_after_entry:
        half = _half_spread(bar, cfg)
        if trade.direction == "long":
            reason_hit = _check_long_hits(bar, trade.stop_price, trade.target_price, half)
        else:
            reason_hit = _check_short_hits(bar, trade.stop_price, trade.target_price, half)

        if reason_hit is not None:
            reason, price = reason_hit
            return bar.timestamp, _round_price(price), reason

    if not candles_after_entry:
        return None, None, "no_data"

    last = candles_after_entry[-1]
    half = _half_spread(last, cfg)
    if trade.direction == "long":
        exit_price = last.close - half
    else:
        exit_price = last.close + half
    return last.timestamp, _round_price(exit_price), "time_exit"
