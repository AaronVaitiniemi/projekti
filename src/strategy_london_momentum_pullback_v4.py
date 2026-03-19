from __future__ import annotations

from datetime import datetime
import os
from typing import Sequence

from .pip_utils import pip_size_for_symbol
from .sessions import TRADE_WINDOW, candles_in_window
from .trading_types import BarRecord, Trade


def _pip_size(cfg: dict[str, str], symbol: str | None = None) -> float:
    if "PIP_SIZE" in cfg:
        return float(cfg["PIP_SIZE"])
    sym = symbol or str(cfg.get("SYMBOL", os.environ.get("SYMBOL", ""))).upper()
    return pip_size_for_symbol(sym)


def _cfg_float(cfg: dict, key: str, default: float) -> float:
    value = cfg.get(key, default)
    return float(value)


def _cfg_int(cfg: dict, key: str, default: int) -> int:
    value = cfg.get(key, default)
    return int(value)


def _level(levels: dict, *keys: str) -> float:
    for key in keys:
        if key in levels:
            return float(levels[key])
    raise KeyError(f"Missing level: {keys}")


def _minutes_from_trade_start(entry_time: datetime) -> int:
    trade_start = datetime.combine(entry_time.date(), TRADE_WINDOW.start, entry_time.tzinfo)
    return int((entry_time - trade_start).total_seconds() // 60)


def _build_trade(
    *,
    direction: str,
    entry_bar: BarRecord,
    as_range_pips: float,
    pullback_bars: int,
    stop_price: float,
    tp_r: float,
) -> Trade | None:
    if direction == "long":
        risk_distance = entry_bar.close - stop_price
        if risk_distance <= 0:
            return None
        target_price = entry_bar.close + (tp_r * risk_distance)
    else:
        risk_distance = stop_price - entry_bar.close
        if risk_distance <= 0:
            return None
        target_price = entry_bar.close - (tp_r * risk_distance)

    minutes_from_open = _minutes_from_trade_start(entry_bar.timestamp)
    meta: dict[str, float | int] = {
        "as_range_pips": as_range_pips,
        "sweep_size_pips": 0.0,
        "reclaim_bars": pullback_bars,
        "minutes_from_trade_start": minutes_from_open,
    }

    return Trade(
        direction=direction,
        entry_time=entry_bar.timestamp,
        entry_price=entry_bar.close,
        stop_price=stop_price,
        target_price=target_price,
        meta=meta,
    )


def generate_trades_for_day(
    day_candles: Sequence[BarRecord],
    levels: dict,
    cfg: dict,
) -> list[Trade]:
    as_high = _level(levels, "AS_high", "as_high")
    as_low = _level(levels, "AS_low", "as_low")
    pip = _pip_size(cfg)
    as_range_pips = (as_high - as_low) / pip

    impulse_min_pips = _cfg_float(cfg, "IMPULSE_MIN_PIPS", 5.0)
    impulse_body_min_frac = _cfg_float(cfg, "IMPULSE_BODY_MIN_FRAC", 0.6)
    max_pullback_bars = _cfg_int(cfg, "MAX_PULLBACK_BARS", 3)
    pullback_frac = _cfg_float(cfg, "PULLBACK_FRAC", 0.5)
    entry_confirm_bars = max(1, _cfg_int(cfg, "ENTRY_CONFIRM_BARS", 1))
    sl_buffer_pips = _cfg_float(cfg, "SL_BUFFER_PIPS", 2.0)
    tp_r = _cfg_float(cfg, "TP_R", 1.0)
    min_entry_minutes = _cfg_int(cfg, "MIN_ENTRY_MINUTES_FROM_TRADE_START", 30)

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)

    def entry_is_allowed(entry_bar: BarRecord) -> bool:
        return _minutes_from_trade_start(entry_bar.timestamp) >= min_entry_minutes

    for i, bar in enumerate(london_bars):
        body = abs(bar.close - bar.open)
        rng = bar.high - bar.low
        if rng <= 0:
            continue
        body_pips = body / pip
        body_frac = body / rng
        if body_pips < impulse_min_pips or body_frac < impulse_body_min_frac:
            continue

        if bar.close > bar.open:
            direction = "long"
        elif bar.close < bar.open:
            direction = "short"
        else:
            continue

        impulse_body = body
        impulse_high = bar.high
        impulse_low = bar.low

        pullback_idx = None
        pullback_extreme = None
        search_end = min(i + 1 + max_pullback_bars, len(london_bars))
        for j in range(i + 1, search_end):
            candidate = london_bars[j]
            if direction == "long":
                retrace = bar.close - candidate.low
                if retrace >= pullback_frac * impulse_body:
                    pullback_idx = j
                    pullback_extreme = candidate.low
                    break
            else:
                retrace = candidate.high - bar.close
                if retrace >= pullback_frac * impulse_body:
                    pullback_idx = j
                    pullback_extreme = candidate.high
                    break

        if pullback_idx is None:
            continue

        confirm_count = 0
        for k in range(pullback_idx + 1, len(london_bars)):
            candidate = london_bars[k]
            if direction == "long":
                confirming = candidate.close > candidate.open
            else:
                confirming = candidate.close < candidate.open

            if confirming:
                confirm_count += 1
            else:
                confirm_count = 0

            if confirm_count >= entry_confirm_bars:
                if not entry_is_allowed(candidate):
                    return []
                if direction == "long":
                    extreme = min(impulse_low, pullback_extreme or impulse_low)
                    stop_price = extreme - (sl_buffer_pips * pip)
                else:
                    extreme = max(impulse_high, pullback_extreme or impulse_high)
                    stop_price = extreme + (sl_buffer_pips * pip)

                trade = _build_trade(
                    direction=direction,
                    entry_bar=candidate,
                    as_range_pips=as_range_pips,
                    pullback_bars=pullback_idx - i,
                    stop_price=stop_price,
                    tp_r=tp_r,
                )
                return [trade] if trade else []

    return []
