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
    sweep_extreme: float,
    as_high: float,
    as_low: float,
    as_range_pips: float,
    reclaim_bars: int,
    stop_buffer_pips: float,
    cfg: dict[str, str],
) -> Trade:
    pip = _pip_size(cfg)
    if direction == "long":
        stop_price = sweep_extreme - (stop_buffer_pips * pip)
        sweep_size_pips = (as_low - sweep_extreme) / pip
        target_price = as_high
    else:
        stop_price = sweep_extreme + (stop_buffer_pips * pip)
        sweep_size_pips = (sweep_extreme - as_high) / pip
        target_price = as_low

    minutes_from_open = _minutes_from_trade_start(entry_bar.timestamp)
    meta: dict[str, float | int] = {
        "as_range_pips": as_range_pips,
        "sweep_size_pips": sweep_size_pips,
        "reclaim_bars": reclaim_bars,
        "minutes_from_trade_start": minutes_from_open,
    }

    return Trade(
        direction=direction,
        entry_time=entry_bar.timestamp,
        entry_price=entry_bar.open,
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
    # Reporter buckets are [min,max), so exclude >= max here as well.
    range_epsilon = 1e-9
    if (as_range_pips + range_epsilon) < range_min or as_range_pips >= range_max:
        return []

    reclaim_exact = _cfg_int(cfg, "RECLAIM_EXACT_BARS", 0)
    reclaim_min = _cfg_int(cfg, "RECLAIM_MIN_BARS", 0)
    sweep_min = _cfg_float(cfg, "SWEEP_MIN_PIPS", 0.0)
    sweep_max = _cfg_float(cfg, "SWEEP_MAX_PIPS", 0.0)
    min_entry_minutes = _cfg_int(cfg, "MIN_ENTRY_MINUTES_FROM_TRADE_START", 30)
    sweep_buffer_pips = _cfg_float(cfg, "SWEEP_BUFFER_PIPS", 2.0)
    reclaim_max_bars = _cfg_int(cfg, "RECLAIM_MAX_BARS", 3)
    stop_buffer_pips = _cfg_float(cfg, "STOP_BUFFER_PIPS", 2.0)

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)
    trades: list[Trade] = []

    def entry_is_allowed(entry_bar: BarRecord) -> bool:
        return _minutes_from_trade_start(entry_bar.timestamp) >= min_entry_minutes

    def reclaim_ok(n: int) -> bool:
        if reclaim_exact > 0:
            return n == reclaim_exact
        if reclaim_min > 0:
            return n >= reclaim_min
        return True

    def sweep_ok(sweep_size_pips: float) -> bool:
        if sweep_min > 0 and sweep_size_pips < sweep_min:
            return False
        if sweep_max > 0 and sweep_size_pips >= sweep_max:
            return False
        return True

    def scan_direction(direction: str) -> Trade | None:
        pending = False
        sweep_idx = -1
        sweep_extreme = 0.0

        for i, bar in enumerate(london_bars):
            if not pending:
                if direction == "long":
                    if bar.low <= as_low - (sweep_buffer_pips * pip):
                        pending = True
                        sweep_idx = i
                        sweep_extreme = bar.low
                        if bar.close > as_low:
                            reclaim_bars = 1
                            if not reclaim_ok(reclaim_bars):
                                pending = False
                                continue
                            sweep_size_pips = (as_low - sweep_extreme) / pip
                            if not sweep_ok(sweep_size_pips):
                                pending = False
                                continue
                            entry_idx = i + 1
                            if entry_idx < len(london_bars):
                                entry_bar = london_bars[entry_idx]
                                if entry_is_allowed(entry_bar):
                                    return _build_trade(
                                        direction=direction,
                                        entry_bar=entry_bar,
                                        sweep_extreme=sweep_extreme,
                                        as_high=as_high,
                                        as_low=as_low,
                                        as_range_pips=as_range_pips,
                                        reclaim_bars=reclaim_bars,
                                        stop_buffer_pips=stop_buffer_pips,
                                        cfg=cfg,
                                    )
                                pending = False
                                continue
                            return None
                else:
                    if bar.high >= as_high + (sweep_buffer_pips * pip):
                        pending = True
                        sweep_idx = i
                        sweep_extreme = bar.high
                        if bar.close < as_high:
                            reclaim_bars = 1
                            if not reclaim_ok(reclaim_bars):
                                pending = False
                                continue
                            sweep_size_pips = (sweep_extreme - as_high) / pip
                            if not sweep_ok(sweep_size_pips):
                                pending = False
                                continue
                            entry_idx = i + 1
                            if entry_idx < len(london_bars):
                                entry_bar = london_bars[entry_idx]
                                if entry_is_allowed(entry_bar):
                                    return _build_trade(
                                        direction=direction,
                                        entry_bar=entry_bar,
                                        sweep_extreme=sweep_extreme,
                                        as_high=as_high,
                                        as_low=as_low,
                                        as_range_pips=as_range_pips,
                                        reclaim_bars=reclaim_bars,
                                        stop_buffer_pips=stop_buffer_pips,
                                        cfg=cfg,
                                    )
                                pending = False
                                continue
                            return None
                continue

            if direction == "long":
                if bar.low < sweep_extreme:
                    sweep_extreme = bar.low
                bars_since = i - sweep_idx + 1
                if bar.close > as_low:
                    if bars_since <= reclaim_max_bars:
                        if not reclaim_ok(bars_since):
                            pending = False
                            continue
                        sweep_size_pips = (as_low - sweep_extreme) / pip
                        if not sweep_ok(sweep_size_pips):
                            pending = False
                            continue
                        entry_idx = i + 1
                        if entry_idx < len(london_bars):
                            entry_bar = london_bars[entry_idx]
                            if entry_is_allowed(entry_bar):
                                return _build_trade(
                                    direction=direction,
                                    entry_bar=entry_bar,
                                    sweep_extreme=sweep_extreme,
                                    as_high=as_high,
                                    as_low=as_low,
                                    as_range_pips=as_range_pips,
                                    reclaim_bars=bars_since,
                                    stop_buffer_pips=stop_buffer_pips,
                                    cfg=cfg,
                                )
                            pending = False
                            continue
                        return None
                    pending = False
                elif bars_since >= reclaim_max_bars:
                    pending = False
            else:
                if bar.high > sweep_extreme:
                    sweep_extreme = bar.high
                bars_since = i - sweep_idx + 1
                if bar.close < as_high:
                    if bars_since <= reclaim_max_bars:
                        if not reclaim_ok(bars_since):
                            pending = False
                            continue
                        sweep_size_pips = (sweep_extreme - as_high) / pip
                        if not sweep_ok(sweep_size_pips):
                            pending = False
                            continue
                        entry_idx = i + 1
                        if entry_idx < len(london_bars):
                            entry_bar = london_bars[entry_idx]
                            if entry_is_allowed(entry_bar):
                                return _build_trade(
                                    direction=direction,
                                    entry_bar=entry_bar,
                                    sweep_extreme=sweep_extreme,
                                    as_high=as_high,
                                    as_low=as_low,
                                    as_range_pips=as_range_pips,
                                    reclaim_bars=bars_since,
                                    stop_buffer_pips=stop_buffer_pips,
                                    cfg=cfg,
                                )
                            pending = False
                            continue
                        return None
                    pending = False
                elif bars_since >= reclaim_max_bars:
                    pending = False

        return None

    trade = scan_direction("long")
    if trade:
        trades.append(trade)

    if len(trades) < 2:
        trade = scan_direction("short")
        if trade:
            trades.append(trade)

    return sorted(trades, key=lambda trade: trade.entry_time)[:2]
