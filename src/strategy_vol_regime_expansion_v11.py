from __future__ import annotations

import os
from datetime import timedelta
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


def _htf_bias(entry_time, cfg: dict) -> str | None:
    h1_map = cfg.get("H1_BIAS_MAP") or {}
    current_hour = floor_to_hour(entry_time)
    prev_hour = current_hour - timedelta(hours=1)
    bias = h1_map.get(prev_hour)
    if not bias:
        return None
    h1_close, h1_ema = bias
    if h1_ema is None:
        return None
    buffer_pips = _cfg_float(cfg, "HTF_BUFFER_PIPS", 2.0)
    pip = _pip_size(cfg)
    buffer = buffer_pips * pip
    bullish = float(h1_close) > (float(h1_ema) + buffer)
    bearish = float(h1_close) < (float(h1_ema) - buffer)
    if bullish:
        return "long"
    if bearish:
        return "short"
    return None


def _htf_allows_entry(direction: str, entry_time, cfg: dict) -> tuple[bool, str]:
    if not bool(cfg.get("HTF_FILTER")):
        return True, "neutral"

    bias = _htf_bias(entry_time, cfg)
    if bias is None:
        return False, "neutral"

    mode = str(cfg.get("HTF_MODE", "veto")).lower()
    if mode == "gate":
        return bias == direction, bias
    if bias == "long" and direction == "short":
        return False, bias
    if bias == "short" and direction == "long":
        return False, bias
    return True, bias


def _compute_atr_by_timestamp(
    candles: Sequence[BarRecord],
    period: int,
) -> dict:
    if period <= 0:
        return {}

    atr_by_ts: dict = {}
    true_ranges: list[float] = []
    rolling_sum = 0.0
    prev_close: float | None = None

    for i, bar in enumerate(candles):
        if prev_close is None:
            tr = bar.high - bar.low
        else:
            tr = max(
                bar.high - bar.low,
                abs(bar.high - prev_close),
                abs(bar.low - prev_close),
            )
        true_ranges.append(tr)
        rolling_sum += tr
        if i >= period:
            rolling_sum -= true_ranges[i - period]

        if i + 1 >= period:
            atr_by_ts[bar.timestamp] = rolling_sum / period

        prev_close = bar.close

    return atr_by_ts


def generate_trades_for_day_v11(
    day_candles: Sequence[BarRecord],
    levels: dict,
    cfg: dict,
    daily_state: dict | None = None,
) -> list[Trade]:
    del levels, daily_state
    if not day_candles:
        return []

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)
    if not london_bars:
        return []

    pip = _pip_size(cfg)
    atr_period = max(1, _cfg_int(cfg, "ATR_PERIOD", 50))
    k_atr_expansion = _cfg_float(cfg, "K_ATR_EXPANSION", 2.0)
    tp_r = _cfg_float(cfg, "TP_R", 1.8)
    min_sl_pips = _cfg_float(cfg, "MIN_SL_PIPS", 8.0)
    max_sl_pips = _cfg_float(cfg, "MAX_SL_PIPS", 40.0)
    max_trades = max(1, _cfg_int(cfg, "MAX_TRADES_PER_DAY", 1))

    atr_by_ts = _compute_atr_by_timestamp(day_candles, atr_period)

    impulse_idx = -1
    direction = ""
    impulse_bar: BarRecord | None = None
    atr_value = None

    for i, bar in enumerate(london_bars):
        atr = atr_by_ts.get(bar.timestamp)
        if atr is None or atr <= 0:
            continue

        bar_range = bar.high - bar.low
        if bar_range <= 0:
            continue

        if bar_range < (k_atr_expansion * atr):
            continue

        body_frac = abs(bar.close - bar.open) / bar_range
        if body_frac < 0.6:
            continue

        if bar.close > bar.open:
            impulse_idx = i
            direction = "long"
            impulse_bar = bar
            atr_value = float(atr)
            break
        if bar.close < bar.open:
            impulse_idx = i
            direction = "short"
            impulse_bar = bar
            atr_value = float(atr)
            break

    if impulse_bar is None or impulse_idx < 0 or atr_value is None:
        return []

    if direction == "long":
        entry_price = impulse_bar.high
        stop_price = impulse_bar.low
    else:
        entry_price = impulse_bar.low
        stop_price = impulse_bar.high

    sl_pips = abs(entry_price - stop_price) / pip
    if sl_pips < min_sl_pips or sl_pips > max_sl_pips:
        return []

    for entry_bar in london_bars[impulse_idx + 1 :]:
        if direction == "long":
            if entry_bar.high < entry_price:
                continue
        else:
            if entry_bar.low > entry_price:
                continue

        allowed_entry, htf_bias = _htf_allows_entry(direction, entry_bar.timestamp, cfg)
        if not allowed_entry:
            continue

        if direction == "long":
            target_price = entry_price + (tp_r * (entry_price - stop_price))
        else:
            target_price = entry_price - (tp_r * (stop_price - entry_price))

        meta: dict[str, float | int | str] = {
            "atr_value": atr_value,
            "k_atr_expansion": k_atr_expansion,
            "sl_pips": sl_pips,
            "htf_bias": htf_bias,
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
