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
    as_high: float,
    as_low: float,
    as_range_pips: float,
    hold_bars: int,
    breakout_pips: float,
    sl_buffer_pips: float,
    tp_r: float,
    cfg: dict[str, str],
) -> Trade:
    pip = _pip_size(cfg)
    if direction == "long":
        stop_price = as_high - (sl_buffer_pips * pip)
        risk_distance = entry_bar.close - stop_price
        target_price = entry_bar.close + (tp_r * risk_distance)
    else:
        stop_price = as_low + (sl_buffer_pips * pip)
        risk_distance = stop_price - entry_bar.close
        target_price = entry_bar.close - (tp_r * risk_distance)

    minutes_from_open = _minutes_from_trade_start(entry_bar.timestamp)
    meta: dict[str, float | int] = {
        "as_range_pips": as_range_pips,
        "sweep_size_pips": 0.0,
        "reclaim_bars": hold_bars,
        "minutes_from_trade_start": minutes_from_open,
        "hold_bars": hold_bars,
        "breakout_pips": breakout_pips,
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
    range_min = _cfg_float(cfg, "AS_RANGE_MIN_PIPS", 20.0)
    range_max = _cfg_float(cfg, "AS_RANGE_MAX_PIPS", 30.0)
    range_epsilon = 1e-9
    if (as_range_pips + range_epsilon) < range_min or as_range_pips >= range_max:
        return []

    breakout_pips = _cfg_float(cfg, "BREAKOUT_PIPS", 2.0)
    hold_bars = max(1, _cfg_int(cfg, "HOLD_BARS", 2))
    sl_buffer_pips = _cfg_float(cfg, "SL_BUFFER_PIPS", 2.0)
    tp_r = _cfg_float(cfg, "TP_R", 1.0)
    min_entry_minutes = _cfg_int(cfg, "MIN_ENTRY_MINUTES_FROM_TRADE_START", 30)

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)
    trades: list[Trade] = []

    def entry_is_allowed(entry_bar: BarRecord) -> bool:
        return _minutes_from_trade_start(entry_bar.timestamp) >= min_entry_minutes

    def scan_direction(direction: str) -> Trade | None:
        breakout_level = (
            as_high + (breakout_pips * pip)
            if direction == "long"
            else as_low - (breakout_pips * pip)
        )
        breakout_seen = False
        hold_count = 0

        for bar in london_bars:
            if direction == "long":
                if bar.high >= breakout_level:
                    breakout_seen = True
                if not breakout_seen:
                    continue
                if bar.close >= breakout_level:
                    hold_count += 1
                else:
                    hold_count = 0
            else:
                if bar.low <= breakout_level:
                    breakout_seen = True
                if not breakout_seen:
                    continue
                if bar.close <= breakout_level:
                    hold_count += 1
                else:
                    hold_count = 0

            if hold_count >= hold_bars:
                if entry_is_allowed(bar):
                    return _build_trade(
                        direction=direction,
                        entry_bar=bar,
                        as_high=as_high,
                        as_low=as_low,
                        as_range_pips=as_range_pips,
                        hold_bars=hold_bars,
                        breakout_pips=breakout_pips,
                        sl_buffer_pips=sl_buffer_pips,
                        tp_r=tp_r,
                        cfg=cfg,
                    )
                return None
        return None

    trade = scan_direction("long")
    if trade:
        trades.append(trade)

    if len(trades) < 2:
        trade = scan_direction("short")
        if trade:
            trades.append(trade)

    return sorted(trades, key=lambda trade: trade.entry_time)[:1]
