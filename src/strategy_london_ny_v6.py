from __future__ import annotations

import os
from typing import Sequence

from .pip_utils import pip_size_for_symbol
from .sessions import LONDON_RANGE_SESSION, NY_SESSION, candles_in_window, summarize_session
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


def _build_trade(
    *,
    direction: str,
    entry_bar: BarRecord,
    sweep_extreme: float,
    range_high: float,
    range_low: float,
    range_pips: float,
    reclaim_bars: int,
    stop_buffer_pips: float,
    cfg: dict[str, str],
) -> Trade:
    pip = _pip_size(cfg)
    if direction == "long":
        stop_price = sweep_extreme - (stop_buffer_pips * pip)
        sweep_size_pips = (range_low - sweep_extreme) / pip
        target_price = range_high
    else:
        stop_price = sweep_extreme + (stop_buffer_pips * pip)
        sweep_size_pips = (sweep_extreme - range_high) / pip
        target_price = range_low

    meta: dict[str, float | int] = {
        "as_range_pips": range_pips,
        "sweep_size_pips": sweep_size_pips,
        "reclaim_bars": reclaim_bars,
        "minutes_from_trade_start": 0,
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
    if not day_candles:
        return []
    trade_date = day_candles[0].timestamp.date()
    london_summary = summarize_session(trade_date, day_candles, LONDON_RANGE_SESSION)
    if london_summary is None:
        return []

    range_high = london_summary.high
    range_low = london_summary.low
    pip = _pip_size(cfg)
    range_pips = (range_high - range_low) / pip
    range_min = _cfg_float(cfg, "AS_RANGE_MIN_PIPS", 20.0)
    range_max = _cfg_float(cfg, "AS_RANGE_MAX_PIPS", 30.0)
    range_epsilon = 1e-9
    if (range_pips + range_epsilon) < range_min or range_pips >= range_max:
        return []

    reclaim_exact = _cfg_int(cfg, "RECLAIM_EXACT_BARS", 0)
    reclaim_min = _cfg_int(cfg, "RECLAIM_MIN_BARS", 0)
    sweep_min = _cfg_float(cfg, "SWEEP_MIN_PIPS", 0.0)
    sweep_max = _cfg_float(cfg, "SWEEP_MAX_PIPS", 0.0)
    sweep_buffer_pips = _cfg_float(cfg, "SWEEP_BUFFER_PIPS", 2.0)
    reclaim_max_bars = _cfg_int(cfg, "RECLAIM_MAX_BARS", 3)
    stop_buffer_pips = _cfg_float(cfg, "SL_BUFFER_PIPS", 2.0)



    ny_bars = candles_in_window(day_candles, NY_SESSION)
    trades: list[Trade] = []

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

        for i, bar in enumerate(ny_bars):
            if not pending:
                if direction == "long":
                    if bar.low <= range_low - (sweep_buffer_pips * pip):
                        pending = True
                        sweep_idx = i
                        sweep_extreme = bar.low
                        if bar.close > range_low:
                            reclaim_bars = 1
                            if not reclaim_ok(reclaim_bars):
                                continue
                            sweep_size_pips = (range_low - sweep_extreme) / pip
                            if not sweep_ok(sweep_size_pips):
                                pending = False
                                continue
                            entry_idx = i + 1
                            if entry_idx < len(ny_bars):
                                entry_bar = ny_bars[entry_idx]
                                return _build_trade(
                                    direction=direction,
                                    entry_bar=entry_bar,
                                    sweep_extreme=sweep_extreme,
                                    range_high=range_high,
                                    range_low=range_low,
                                    range_pips=range_pips,
                                    reclaim_bars=reclaim_bars,
                                    stop_buffer_pips=stop_buffer_pips,
                                    cfg=cfg,
                                )
                            return None
                else:
                    if bar.high >= range_high + (sweep_buffer_pips * pip):
                        pending = True
                        sweep_idx = i
                        sweep_extreme = bar.high
                        if bar.close < range_high:
                            reclaim_bars = 1
                            if not reclaim_ok(reclaim_bars):
                                continue
                            sweep_size_pips = (sweep_extreme - range_high) / pip
                            if not sweep_ok(sweep_size_pips):
                                pending = False
                                continue
                            entry_idx = i + 1
                            if entry_idx < len(ny_bars):
                                entry_bar = ny_bars[entry_idx]
                                return _build_trade(
                                    direction=direction,
                                    entry_bar=entry_bar,
                                    sweep_extreme=sweep_extreme,
                                    range_high=range_high,
                                    range_low=range_low,
                                    range_pips=range_pips,
                                    reclaim_bars=reclaim_bars,
                                    stop_buffer_pips=stop_buffer_pips,
                                    cfg=cfg,
                                )
                            return None
                continue

            if direction == "long":
                if bar.low < sweep_extreme:
                    sweep_extreme = bar.low
                bars_since = i - sweep_idx + 1
                if bar.close > range_low:
                    if bars_since <= reclaim_max_bars:
                        if not reclaim_ok(bars_since):
                            continue
                        sweep_size_pips = (range_low - sweep_extreme) / pip
                        if not sweep_ok(sweep_size_pips):
                            pending = False
                            continue
                        entry_idx = i + 1
                        if entry_idx < len(ny_bars):
                            entry_bar = ny_bars[entry_idx]
                            return _build_trade(
                                direction=direction,
                                entry_bar=entry_bar,
                                sweep_extreme=sweep_extreme,
                                range_high=range_high,
                                range_low=range_low,
                                range_pips=range_pips,
                                reclaim_bars=bars_since,
                                stop_buffer_pips=stop_buffer_pips,
                                cfg=cfg,
                            )
                        return None
                    pending = False
                elif bars_since >= reclaim_max_bars:
                    pending = False
            else:
                if bar.high > sweep_extreme:
                    sweep_extreme = bar.high
                bars_since = i - sweep_idx + 1
                if bar.close < range_high:
                    if bars_since <= reclaim_max_bars:
                        if not reclaim_ok(bars_since):
                            continue
                        sweep_size_pips = (sweep_extreme - range_high) / pip
                        if not sweep_ok(sweep_size_pips):
                            pending = False
                            continue
                        entry_idx = i + 1
                        if entry_idx < len(ny_bars):
                            entry_bar = ny_bars[entry_idx]
                            return _build_trade(
                                direction=direction,
                                entry_bar=entry_bar,
                                sweep_extreme=sweep_extreme,
                                range_high=range_high,
                                range_low=range_low,
                                range_pips=range_pips,
                                reclaim_bars=bars_since,
                                stop_buffer_pips=stop_buffer_pips,
                                cfg=cfg,
                            )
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
