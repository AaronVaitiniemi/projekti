from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Sequence

from .pip_utils import pip_size_for_symbol
from .sessions import TRADE_WINDOW, candles_in_window
from .timeframes import floor_to_hour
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
    entry_price: float,
    stop_price: float,
    as_range_pips: float,
    c_asia_min_pips: float,
    break_min_pips: float,
    c_impulse_min_pips: float,
    impulse_pips: float,
    pullback_bars: int,
    retrace_frac: float,
    tp_r: float,
    sl_pips: float,
    cfg: dict[str, str],
) -> Trade:
    if direction == "long":
        target_price = entry_price + (tp_r * (entry_price - stop_price))
    else:
        target_price = entry_price - (tp_r * (stop_price - entry_price))

    htf_bias = _htf_bias(entry_bar.timestamp, cfg)
    meta: dict[str, float | int | str | None] = {
        "as_range_pips": as_range_pips,
        "c_asia_min_pips": c_asia_min_pips,
        "minutes_from_trade_start": _minutes_from_trade_start(entry_bar.timestamp),
        "c_break_min_pips": break_min_pips,
        "c_impulse_min_pips": c_impulse_min_pips,
        "impulse_pips": impulse_pips,
        "c_pullback_bars": pullback_bars,
        "c_retrace_frac": retrace_frac,
        "sl_pips": sl_pips,
        "tp_r": tp_r,
        "htf_bias": htf_bias if htf_bias is not None else "neutral",
        "htf_mode": str(cfg.get("HTF_MODE", "veto")).lower(),
        "htf_buffer_pips": _cfg_float(cfg, "HTF_BUFFER_PIPS", 2.0),
    }
    return Trade(
        direction=direction,
        entry_time=entry_bar.timestamp,
        entry_price=entry_price,
        stop_price=stop_price,
        target_price=target_price,
        meta=meta,
    )


def _breakout_direction(
    bar: BarRecord,
    *,
    as_high: float,
    as_low: float,
    break_min_pips: float,
    pip: float,
) -> str | None:
    long_level = as_high + (break_min_pips * pip)
    short_level = as_low - (break_min_pips * pip)

    long_trigger = bar.close > long_level
    short_trigger = bar.close < short_level
    if not (long_trigger or short_trigger):
        return None

    if long_trigger and short_trigger:
        asia_mid = (as_high + as_low) / 2.0
        return "long" if bar.close >= asia_mid else "short"
    if long_trigger:
        return "long"
    return "short"


def _raw_h1_bias_at_time(entry_time: datetime, cfg: dict) -> object | None:
    h1_map = cfg.get("H1_BIAS_MAP")
    if h1_map is None:
        return None

    current_hour = floor_to_hour(entry_time)
    prev_hour = current_hour - timedelta(hours=1)

    if callable(h1_map):
        try:
            return h1_map(prev_hour)
        except TypeError:
            return None
    if hasattr(h1_map, "get"):
        return h1_map.get(prev_hour)
    try:
        return h1_map[prev_hour]
    except Exception:
        return None


def _htf_bias(entry_time: datetime, cfg: dict) -> str | None:
    raw_bias = _raw_h1_bias_at_time(entry_time, cfg)
    if raw_bias is None:
        return None

    if isinstance(raw_bias, str):
        normalized = raw_bias.strip().lower()
        if normalized in {"long", "bull", "bullish"}:
            return "long"
        if normalized in {"short", "bear", "bearish"}:
            return "short"
        return None

    if isinstance(raw_bias, (tuple, list)) and len(raw_bias) >= 2:
        h1_close, h1_ema = raw_bias[0], raw_bias[1]
        if h1_ema is None:
            return None
        buffer_pips = _cfg_float(cfg, "HTF_BUFFER_PIPS", 2.0)
        buffer = buffer_pips * _pip_size(cfg)
        bullish = float(h1_close) > (float(h1_ema) + buffer)
        bearish = float(h1_close) < (float(h1_ema) - buffer)
        if bullish:
            return "long"
        if bearish:
            return "short"
    return None


def _htf_allows_entry(direction: str, entry_time: datetime, cfg: dict) -> bool:
    if not bool(cfg.get("HTF_FILTER")):
        return True

    mode = str(cfg.get("HTF_MODE", "veto")).lower()
    bias = _htf_bias(entry_time, cfg)

    if mode == "gate":
        return bias == direction
    if bias == "long" and direction == "short":
        return False
    if bias == "short" and direction == "long":
        return False
    return True


def generate_trades_for_day_v9(
    day_candles: Sequence[BarRecord],
    levels: dict,
    cfg: dict,
    daily_state: dict | None = None,
) -> list[Trade]:
    del daily_state
    if not day_candles:
        return []

    pip = _pip_size(cfg)
    normalized_levels = {str(key).lower(): value for key, value in levels.items()}
    as_high = _level(normalized_levels, "as_high")
    as_low = _level(normalized_levels, "as_low")
    as_range_pips = (as_high - as_low) / pip

    range_min = _cfg_float(cfg, "AS_RANGE_MIN_PIPS", 10.0)
    range_max = _cfg_float(cfg, "AS_RANGE_MAX_PIPS", 30.0)
    if "C_ASIA_MIN_PIPS" in cfg:
        c_asia_min_pips = _cfg_float(cfg, "C_ASIA_MIN_PIPS", range_min)
    else:
        c_asia_min_pips = range_min
    c_impulse_min_pips = _cfg_float(cfg, "C_IMPULSE_MIN_PIPS", 12.0)
    range_epsilon = 1e-9
    if (as_range_pips + range_epsilon) < range_min or (as_range_pips - range_epsilon) > range_max:
        return []
    if as_range_pips < c_asia_min_pips:
        return []

    break_min_pips = _cfg_float(cfg, "C_BREAK_MIN_PIPS", 6.0)
    impulse_body_min_frac = _cfg_float(cfg, "C_IMPULSE_BODY_MIN_FRAC", 0.6)
    pullback_max_bars = max(1, _cfg_int(cfg, "C_PULLBACK_MAX_BARS", 3))
    retrace_max_frac = _cfg_float(cfg, "C_RETRACE_MAX_FRAC", 0.5)
    tp_r = _cfg_float(cfg, "C_TP_R", 1.8)
    min_sl_pips = _cfg_float(cfg, "MIN_SL_PIPS", 8.0)
    max_sl_pips = _cfg_float(cfg, "MAX_SL_PIPS", 35.0)
    max_trades = max(1, _cfg_int(cfg, "MAX_TRADES_PER_DAY", 1))

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)
    if len(london_bars) < 3:
        return []

    for i, break_bar in enumerate(london_bars):
        direction = _breakout_direction(
            break_bar,
            as_high=as_high,
            as_low=as_low,
            break_min_pips=break_min_pips,
            pip=pip,
        )
        if direction is None:
            continue
        if not _htf_allows_entry(direction, break_bar.timestamp, cfg):
            continue

        bar_range = break_bar.high - break_bar.low
        body_frac = 0.0 if bar_range <= 0 else abs(break_bar.close - break_bar.open) / bar_range
        if body_frac < impulse_body_min_frac:
            continue
        if direction == "long":
            impulse_pips = (break_bar.high - as_high) / pip
        else:
            impulse_pips = (as_low - break_bar.low) / pip
        if impulse_pips < c_impulse_min_pips:
            continue

        for entry_idx in range(i + 2, len(london_bars)):
            pullback_start = i + 1
            pullback_bars = entry_idx - pullback_start
            if pullback_bars <= 0:
                continue
            if pullback_bars > pullback_max_bars:
                break

            pb_slice = london_bars[pullback_start:entry_idx]
            if not pb_slice:
                continue

            if direction == "long":
                if any(pb_bar.close < as_high for pb_bar in pb_slice):
                    break
                pullback_low = min(pb_bar.low for pb_bar in pb_slice)
                pb_high = max(pb_bar.high for pb_bar in pb_slice)
                impulse = max(1e-9, break_bar.close - as_high)
                retrace = break_bar.close - pullback_low
                retrace_frac = retrace / impulse
                if retrace_frac > retrace_max_frac:
                    break

                entry_bar = london_bars[entry_idx]
                if entry_bar.high < pb_high:
                    continue

                entry_price = pb_high
                stop_price = pullback_low
            else:
                if any(pb_bar.close > as_low for pb_bar in pb_slice):
                    break
                pullback_high = max(pb_bar.high for pb_bar in pb_slice)
                pb_low = min(pb_bar.low for pb_bar in pb_slice)
                impulse = max(1e-9, as_low - break_bar.close)
                retrace = pullback_high - break_bar.close
                retrace_frac = retrace / impulse
                if retrace_frac > retrace_max_frac:
                    break

                entry_bar = london_bars[entry_idx]
                if entry_bar.low > pb_low:
                    continue

                entry_price = pb_low
                stop_price = pullback_high

            sl_pips = abs(entry_price - stop_price) / pip
            if sl_pips < min_sl_pips or sl_pips > max_sl_pips:
                continue
            if not _htf_allows_entry(direction, entry_bar.timestamp, cfg):
                continue

            trade = _build_trade(
                direction=direction,
                entry_bar=entry_bar,
                entry_price=entry_price,
                stop_price=stop_price,
                as_range_pips=as_range_pips,
                c_asia_min_pips=c_asia_min_pips,
                break_min_pips=break_min_pips,
                c_impulse_min_pips=c_impulse_min_pips,
                impulse_pips=impulse_pips,
                pullback_bars=pullback_bars,
                retrace_frac=retrace_frac,
                tp_r=tp_r,
                sl_pips=sl_pips,
                cfg=cfg,
            )
            return [trade][:max_trades]

    return []
