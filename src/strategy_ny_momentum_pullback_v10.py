from __future__ import annotations

import os
from datetime import time, timedelta
from zoneinfo import ZoneInfo
from typing import Sequence

from .pip_utils import pip_size_for_symbol
from .timeframes import floor_to_hour
from .trading_types import BarRecord, Trade

NY_TZ = ZoneInfo("America/New_York")
UTC_TZ = ZoneInfo("UTC")
NY_WINDOW_START = time(hour=8, minute=30)
NY_WINDOW_END = time(hour=11, minute=30)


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


def _bar_time_ny(bar: BarRecord):
    ts = bar.timestamp
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC_TZ)
    return ts.astimezone(NY_TZ)


def _in_ny_window(bar: BarRecord) -> bool:
    local_time = _bar_time_ny(bar).time()
    return NY_WINDOW_START <= local_time < NY_WINDOW_END


def _raw_h1_bias_at_time(entry_time, cfg: dict) -> object | None:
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


def _htf_bias(entry_time, cfg: dict) -> str | None:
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


def _htf_allows_entry(direction: str, entry_time, cfg: dict) -> tuple[bool, str]:
    bias = _htf_bias(entry_time, cfg)
    bias_label = bias if bias is not None else "neutral"
    if not bool(cfg.get("HTF_FILTER")):
        return True, bias_label

    mode = str(cfg.get("HTF_MODE", "veto")).lower()
    if mode == "gate":
        return bias == direction, bias_label
    if bias == "long" and direction == "short":
        return False, bias_label
    if bias == "short" and direction == "long":
        return False, bias_label
    return True, bias_label


def generate_trades_for_day_v10(
    day_candles: Sequence[BarRecord],
    levels: dict,
    cfg: dict,
    daily_state: dict | None = None,
) -> list[Trade]:
    del levels, daily_state
    if not day_candles:
        return []

    pip = _pip_size(cfg)
    impulse_min_pips = _cfg_float(cfg, "NY_IMPULSE_MIN_PIPS", 8.0)
    impulse_body_min_frac = _cfg_float(cfg, "NY_IMPULSE_BODY_MIN_FRAC", 0.6)
    lookback_bars = max(1, _cfg_int(cfg, "NY_LOOKBACK_BARS", 6))
    pullback_max_bars = max(1, _cfg_int(cfg, "NY_PULLBACK_MAX_BARS", 4))
    pullback_frac_max = _cfg_float(cfg, "NY_PULLBACK_FRAC_MAX", 0.55)
    entry_confirm_bars = max(1, _cfg_int(cfg, "NY_ENTRY_CONFIRM_BARS", 1))
    tp_r = _cfg_float(cfg, "TP_R", 1.8)
    min_sl_pips = _cfg_float(cfg, "MIN_SL_PIPS", 8.0)
    max_sl_pips = _cfg_float(cfg, "MAX_SL_PIPS", 35.0)
    max_trades = max(1, _cfg_int(cfg, "MAX_TRADES_PER_DAY", 1))

    ny_bars = [bar for bar in day_candles if _in_ny_window(bar)]
    if len(ny_bars) < 3:
        return []

    impulse_idx = -1
    direction: str | None = None
    impulse_range_pips = 0.0
    impulse_body_frac = 0.0

    for i, bar in enumerate(ny_bars[:lookback_bars]):
        bar_range = bar.high - bar.low
        if bar_range <= 0:
            continue
        bar_range_pips = bar_range / pip
        body_frac = abs(bar.close - bar.open) / bar_range
        if bar_range_pips < impulse_min_pips or body_frac < impulse_body_min_frac:
            continue
        if bar.close > bar.open:
            impulse_idx = i
            direction = "long"
            impulse_range_pips = bar_range_pips
            impulse_body_frac = body_frac
            break
        if bar.close < bar.open:
            impulse_idx = i
            direction = "short"
            impulse_range_pips = bar_range_pips
            impulse_body_frac = body_frac
            break

    if impulse_idx < 0 or direction is None:
        return []

    impulse_bar = ny_bars[impulse_idx]
    impulse_start_level = impulse_bar.open
    impulse_anchor = impulse_bar.close
    pullback_start = impulse_idx + 1
    if pullback_start >= len(ny_bars):
        return []

    max_pb_end = min(len(ny_bars) - 1, impulse_idx + pullback_max_bars)
    for pb_end in range(pullback_start, max_pb_end + 1):
        pb_slice = ny_bars[pullback_start : pb_end + 1]
        if not pb_slice:
            continue

        if direction == "long":
            pullback_extreme = min(bar.low for bar in pb_slice)
            trigger_level = max(bar.high for bar in pb_slice)
            denom = max(1e-9, impulse_anchor - impulse_start_level)
            retrace_frac = (impulse_anchor - pullback_extreme) / denom
        else:
            pullback_extreme = max(bar.high for bar in pb_slice)
            trigger_level = min(bar.low for bar in pb_slice)
            denom = max(1e-9, impulse_start_level - impulse_anchor)
            retrace_frac = (pullback_extreme - impulse_anchor) / denom

        if retrace_frac > pullback_frac_max:
            break

        confirm_start = pb_end + 1
        confirm_end = min(len(ny_bars) - 1, pb_end + entry_confirm_bars)
        for entry_idx in range(confirm_start, confirm_end + 1):
            entry_bar = ny_bars[entry_idx]
            if direction == "long":
                if entry_bar.high < trigger_level:
                    continue
                entry_price = trigger_level
                stop_price = pullback_extreme
                sl_pips = (entry_price - stop_price) / pip
            else:
                if entry_bar.low > trigger_level:
                    continue
                entry_price = trigger_level
                stop_price = pullback_extreme
                sl_pips = (stop_price - entry_price) / pip

            if sl_pips < min_sl_pips or sl_pips > max_sl_pips:
                continue

            allowed, htf_bias = _htf_allows_entry(direction, entry_bar.timestamp, cfg)
            if not allowed:
                continue

            if direction == "long":
                target_price = entry_price + (tp_r * (entry_price - stop_price))
            else:
                target_price = entry_price - (tp_r * (stop_price - entry_price))

            meta: dict[str, float | int | str] = {
                "ny_impulse_min_pips": impulse_min_pips,
                "ny_pullback_max_bars": pullback_max_bars,
                "ny_pullback_frac_max": pullback_frac_max,
                "impulse_range_pips": impulse_range_pips,
                "impulse_body_frac": impulse_body_frac,
                "retrace_frac": retrace_frac,
                "sl_pips": sl_pips,
                "tp_r": tp_r,
                "htf_bias": htf_bias,
                "htf_mode": str(cfg.get("HTF_MODE", "veto")).lower(),
            }
            trade = Trade(
                direction=direction,
                entry_time=entry_bar.timestamp,
                entry_price=entry_price,
                stop_price=stop_price,
                target_price=target_price,
                meta=meta,
            )
            return [trade][:max_trades]

    return []
