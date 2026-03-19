from __future__ import annotations

import os
from datetime import datetime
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
    entry_time: datetime,
    entry_price: float,
    as_high: float,
    as_low: float,
    as_range_pips: float,
    sl_buffer_pips: float,
    tp_r: float,
    cfg: dict[str, str],
) -> Trade:
    pip = _pip_size(cfg)
    if direction == "long":
        stop_price = as_low - (sl_buffer_pips * pip)
        risk_distance = entry_price - stop_price
        target_price = entry_price + (tp_r * risk_distance)
    else:
        stop_price = as_high + (sl_buffer_pips * pip)
        risk_distance = stop_price - entry_price
        target_price = entry_price - (tp_r * risk_distance)

    minutes_from_open = _minutes_from_trade_start(entry_time)
    meta: dict[str, float | int] = {
        "as_range_pips": as_range_pips,
        "sweep_size_pips": 0.0,
        "reclaim_bars": 0,
        "minutes_from_trade_start": minutes_from_open,
    }

    return Trade(
        direction=direction,
        entry_time=entry_time,
        entry_price=entry_price,
        stop_price=stop_price,
        target_price=target_price,
        meta=meta,
    )


def generate_trades_for_day_v8(
    day_candles: Sequence[BarRecord],
    levels: dict,
    cfg: dict,
    daily_state: dict | None = None,
) -> list[Trade]:
    if not day_candles:
        return []

    as_high = _level(levels, "AS_high", "as_high")
    as_low = _level(levels, "AS_low", "as_low")
    pip = _pip_size(cfg)
    as_range_pips = (as_high - as_low) / pip

    range_min = _cfg_float(cfg, "AS_RANGE_MIN_PIPS", 10.0)
    range_max = _cfg_float(cfg, "AS_RANGE_MAX_PIPS", 22.0)
    range_epsilon = 1e-9
    if (as_range_pips + range_epsilon) < range_min or (as_range_pips - range_epsilon) > range_max:
        return []

    atr_pips = None if daily_state is None else daily_state.get("atr_pips")
    if atr_pips is None:
        return []

    k_asia_atr = _cfg_float(cfg, "K_ASIA_ATR", 0.55)
    if as_range_pips > (k_asia_atr * float(atr_pips)):
        return []

    breakout_pips = _cfg_float(cfg, "BREAKOUT_PIPS", 1.5)
    sl_buffer_pips = _cfg_float(cfg, "SL_BUFFER_PIPS", 0.5)
    tp_r = _cfg_float(cfg, "TP_R", 1.8)
    min_sl_pips = _cfg_float(cfg, "MIN_SL_PIPS", 8.0)
    max_sl_pips = _cfg_float(cfg, "MAX_SL_PIPS", 35.0)
    max_trades = max(1, _cfg_int(cfg, "MAX_TRADES_PER_DAY", 1))

    long_level = as_high + (breakout_pips * pip)
    short_level = as_low - (breakout_pips * pip)
    asia_mid = (as_high + as_low) / 2.0

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)
    for bar in london_bars:
        long_trigger = bar.high >= long_level
        short_trigger = bar.low <= short_level
        if not (long_trigger or short_trigger):
            continue

        if long_trigger and short_trigger:
            direction = "long" if bar.close >= asia_mid else "short"
        elif long_trigger:
            direction = "long"
        else:
            direction = "short"

        entry_price = long_level if direction == "long" else short_level

        if direction == "long":
            stop_price = as_low - (sl_buffer_pips * pip)
        else:
            stop_price = as_high + (sl_buffer_pips * pip)

        sl_dist_pips = abs(entry_price - stop_price) / pip
        if sl_dist_pips < min_sl_pips or sl_dist_pips > max_sl_pips:
            return []

        trade = _build_trade(
            direction=direction,
            entry_time=bar.timestamp,
            entry_price=entry_price,
            as_high=as_high,
            as_low=as_low,
            as_range_pips=as_range_pips,
            sl_buffer_pips=sl_buffer_pips,
            tp_r=tp_r,
            cfg=cfg,
        )
        return [trade][:max_trades]

    return []
