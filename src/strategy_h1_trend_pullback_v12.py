from __future__ import annotations

import atexit
import os
import math
from datetime import datetime, timedelta, timezone
from typing import Sequence

from .pip_utils import pip_size_for_symbol
from .timeframes import OHLC, floor_to_hour
from .trading_types import BarRecord, Trade


V12_DIAG = {
    "seen": 0,
    "no_h1": 0,
    "not_enough_h1": 0,
    "atr_invalid": 0,
    "trend_fail": 0,
    "no_pullback": 0,
    "pullback_fail": 0,
    "cooldown": 0,
    "no_m5_entry": 0,
    "m5_window_empty": 0,
    "m5_break_not_found": 0,
    "sl_bounds": 0,
    "sl_atr_bounds": 0,
    "entry_too_late": 0,
    "evaluated_hours": 0,
    "emitted": 0,
}

V12_VERSION = "v12_entry_patch_2026-02-18_B"

V12_STATE: dict[str, dict] = {}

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


def _inc_diag(key: str) -> None:
    if key in V12_DIAG:
        V12_DIAG[key] += 1


@atexit.register
def _print_v12_diag() -> None:
    print("V12_VERSION:", V12_VERSION)
    print("V12_DIAG:", V12_DIAG)


def _pullback_bars(
    h1_bars: list[OHLC],
    end_idx: int,
    count: int,
) -> list[OHLC] | None:
    start_idx = end_idx - count + 1
    if start_idx < 0:
        return None
    return h1_bars[start_idx : end_idx + 1]


def _state_for_symbol(symbol: str) -> dict:
    if symbol not in V12_STATE:
        V12_STATE[symbol] = {
            "h1_bars": [],
            "ema": [],
            "atr": [],
            "tr_values": [],
            "last_hour": None,
            "last_trade_h1_time": None,
            "last_seen_ts": None,
            "m5_bars": [],
            "m5_last_ts": None,
        }
    return V12_STATE[symbol]


def _reset_state(state: dict) -> None:
    state["h1_bars"] = []
    state["ema"] = []
    state["atr"] = []
    state["tr_values"] = []
    state["last_hour"] = None
    state["last_trade_h1_time"] = None
    state["last_seen_ts"] = None
    state["m5_bars"] = []
    state["m5_last_ts"] = None


def _append_h1_from_m5(
    state: dict,
    day_candles: Sequence[BarRecord],
    ema_period: int,
    atr_period: int,
) -> None:
    if not day_candles:
        return
    buckets: dict[datetime, list[BarRecord]] = {}
    for bar in day_candles:
        hour_ts = floor_to_hour(bar.timestamp)
        buckets.setdefault(hour_ts, []).append(bar)

    last_hour = state.get("last_hour")
    new_hours = [hour for hour in sorted(buckets.keys()) if last_hour is None or hour > last_hour]
    if not new_hours:
        return

    alpha = 2.0 / (ema_period + 1.0)
    ema_list: list[float] = state["ema"]
    atr_list: list[float] = state["atr"]
    tr_values: list[float] = state["tr_values"]
    h1_bars: list[OHLC] = state["h1_bars"]
    prev_close = h1_bars[-1].close if h1_bars else None

    for hour_ts in new_hours:
        window = sorted(buckets[hour_ts], key=lambda b: b.timestamp)
        open_ = window[0].open
        high = max(b.high for b in window)
        low = min(b.low for b in window)
        close = window[-1].close
        h1_bar = OHLC(timestamp=hour_ts, open=open_, high=high, low=low, close=close)
        h1_bars.append(h1_bar)

        if ema_list:
            ema_prev = ema_list[-1]
            ema_new = alpha * close + (1.0 - alpha) * ema_prev
        else:
            ema_new = close
        ema_list.append(ema_new)

        high_low = high - low
        if prev_close is None:
            tr = high_low
        else:
            tr = max(high_low, abs(high - prev_close), abs(low - prev_close))
        tr_values.append(tr)
        if len(tr_values) >= atr_period:
            window_tr = tr_values[-atr_period:]
            atr_new = sum(window_tr) / float(atr_period)
        else:
            atr_new = 0.0
        atr_list.append(atr_new)
        prev_close = close

    state["last_hour"] = new_hours[-1]


def generate_trades_for_day_v12(
    day_candles: Sequence[BarRecord],
    levels: dict,
    cfg: dict,
    daily_state: dict | None = None,
) -> list[Trade]:
    del levels, daily_state
    _inc_diag("seen")
    if len(day_candles) < 2:
        return []

    pip = _pip_size(cfg, symbol)
    h1_bars_cfg = cfg.get("H1_BARS")
    h1_ema_cfg = cfg.get("H1_EMA_VALUES")
    h1_index_cfg = cfg.get("H1_INDEX")
    symbol = str(cfg.get("SYMBOL", os.environ.get("SYMBOL", "EURUSD"))).upper()
    ema_period = max(1, _cfg_int(cfg, "H1_EMA_PERIOD", 200))
    atr_period = max(1, _cfg_int(cfg, "H1_ATR_PERIOD", 14))
    pullback_candles = max(1, _cfg_int(cfg, "H1_PULLBACK_MIN_CANDLES", 2))
    ema_slope_lookback = max(1, _cfg_int(cfg, "EMA_SLOPE_LOOKBACK_H1", 12))
    min_trend_dist_atr = _cfg_float(cfg, "MIN_TREND_DIST_ATR", 0.2)
    pullback_min_atr = _cfg_float(cfg, "PULLBACK_MIN_ATR", 0.25)
    cooldown_h1_bars = max(0, _cfg_int(cfg, "COOLDOWN_H1_BARS", 12))
    max_sl_atr = _cfg_float(cfg, "MAX_SL_ATR", 1.2)
    min_sl_atr = _cfg_float(cfg, "MIN_SL_ATR", 0.2)
    min_minutes_before_exit = max(0, _cfg_int(cfg, "MIN_MINUTES_BEFORE_TIME_EXIT", 60))
    tp_r = _cfg_float(cfg, "TP_R", 1.8)
    min_sl_pips = _cfg_float(cfg, "MIN_SL_PIPS", 15.0)
    max_sl_pips = _cfg_float(cfg, "MAX_SL_PIPS", 200.0)
    max_trades = max(1, _cfg_int(cfg, "MAX_TRADES_PER_DAY", 1))

    if h1_bars_cfg is not None and h1_ema_cfg is not None and h1_index_cfg is not None:
        h1_bars: list[OHLC] = list(h1_bars_cfg)
        h1_ema: list[float | None] = list(h1_ema_cfg)
        if not h1_bars:
            _inc_diag("no_h1")
            return []
        h1_idx = len(h1_bars) - 1
        ema_value = h1_ema[h1_idx]
        if ema_value is None:
            _inc_diag("not_enough_h1")
            return []
        h1_bar = h1_bars[h1_idx]
        if h1_bar.close > ema_value:
            trend = "long"
        elif h1_bar.close < ema_value:
            trend = "short"
        else:
            _inc_diag("trend_fail")
            return []

        pullback = _pullback_bars(h1_bars, h1_idx, pullback_candles)
        if not pullback:
            _inc_diag("no_pullback")
            return []
        if trend == "long":
            if not all(pb.close < pb.open for pb in pullback):
                _inc_diag("no_pullback")
                return []
        else:
            if not all(pb.close > pb.open for pb in pullback):
                _inc_diag("no_pullback")
                return []

        pullback_high = max(pb.high for pb in pullback)
        pullback_low = min(pb.low for pb in pullback)

        entry_price = None
        stop_price = None
        sl_pips = None
        entry_time = None
        minutes_to_time_exit = None
        for idx in range(1, len(day_candles)):
            prev_bar = day_candles[idx - 1]
            bar = day_candles[idx]
            if trend == "long":
                if bar.high <= prev_bar.high:
                    continue
                entry_price = prev_bar.high
                stop_price = pullback_low
                sl_pips = (entry_price - stop_price) / pip
            else:
                if bar.low >= prev_bar.low:
                    continue
                entry_price = prev_bar.low
                stop_price = pullback_high
                sl_pips = (stop_price - entry_price) / pip

            entry_time = bar.timestamp
            candidate_ts = entry_time if entry_time.tzinfo else entry_time.replace(tzinfo=timezone.utc)
            forced_exit = datetime(
                candidate_ts.year,
                candidate_ts.month,
                candidate_ts.day,
                23,
                55,
                tzinfo=timezone.utc,
            )
            minutes_left = max(0.0, (forced_exit - candidate_ts).total_seconds() / 60.0)
            if minutes_left < min_minutes_before_exit:
                _inc_diag("entry_too_late")
                entry_price = None
                stop_price = None
                sl_pips = None
                entry_time = None
                continue
            minutes_to_time_exit = minutes_left
            break

        if entry_price is None or stop_price is None or sl_pips is None or entry_time is None:
            _inc_diag("no_m5_entry")
            return []

        if sl_pips < min_sl_pips or sl_pips > max_sl_pips:
            _inc_diag("sl_bounds")
            return []

        if trend == "long":
            target_price = entry_price + (tp_r * (entry_price - stop_price))
        else:
            target_price = entry_price - (tp_r * (stop_price - entry_price))

        meta: dict[str, float | int | str] = {
            "h1_trend": trend,
            "h1_pullback_candles": pullback_candles,
            "sl_pips": sl_pips,
            "minutes_to_time_exit": minutes_to_time_exit,
        }
        trade = Trade(
            direction=trend,
            entry_time=entry_time,
            entry_price=entry_price,
            stop_price=stop_price,
            target_price=target_price,
            meta=meta,
        )
        _inc_diag("emitted")
        return [trade][:max_trades]

    state = _state_for_symbol(symbol)
    first_ts = day_candles[0].timestamp
    last_seen = state.get("last_seen_ts")
    if last_seen is not None and first_ts < last_seen:
        _reset_state(state)
    state["last_seen_ts"] = first_ts

    m5_bars: list[BarRecord] = state["m5_bars"]
    m5_last_ts = state.get("m5_last_ts")
    if m5_last_ts is None:
        m5_bars.extend(day_candles)
    else:
        for bar in day_candles:
            if bar.timestamp > m5_last_ts:
                m5_bars.append(bar)
            elif bar.timestamp == m5_last_ts:
                m5_bars.append(bar)
    if m5_bars:
        m5_bars.sort(key=lambda b: b.timestamp)
        deduped: list[BarRecord] = []
        last_ts = None
        for bar in m5_bars:
            if last_ts is None or bar.timestamp != last_ts:
                deduped.append(bar)
                last_ts = bar.timestamp
        m5_bars[:] = deduped
        state["m5_last_ts"] = m5_bars[-1].timestamp
        last_incoming_ts = day_candles[-1].timestamp
        cutoff = last_incoming_ts - timedelta(days=7)
        m5_bars[:] = [bar for bar in m5_bars if bar.timestamp >= cutoff]
        if m5_bars:
            state["m5_last_ts"] = m5_bars[-1].timestamp

    _append_h1_from_m5(state, day_candles, ema_period, atr_period)
    h1_bars: list[OHLC] = state["h1_bars"]
    h1_ema: list[float] = state["ema"]
    h1_atr: list[float] = state["atr"]
    if not h1_bars:
        _inc_diag("no_h1")
        return []

    warmup_min = max(ema_period, atr_period)
    all_m5 = state["m5_bars"]
    day_start_ts = day_candles[0].timestamp
    day_end_ts = day_candles[-1].timestamp
    day_start_floor = day_start_ts.replace(minute=0, second=0, microsecond=0)
    if day_start_floor < day_start_ts:
        day_start_floor = day_start_floor + timedelta(hours=1)

    current_ts = day_start_floor
    while current_ts <= day_end_ts:
        _inc_diag("evaluated_hours")
        h1_idx = None
        for idx in range(len(h1_bars) - 1, -1, -1):
            if h1_bars[idx].timestamp + timedelta(hours=1) <= current_ts:
                h1_idx = idx
                break
        if h1_idx is None:
            current_ts += timedelta(hours=1)
            continue
        if h1_idx < warmup_min:
            _inc_diag("not_enough_h1")
            current_ts += timedelta(hours=1)
            continue

        ema_value = h1_ema[h1_idx]
        atr_value = h1_atr[h1_idx]
        if atr_value is None or not math.isfinite(float(atr_value)) or atr_value <= 0:
            _inc_diag("atr_invalid")
            return []

        h1_bar = h1_bars[h1_idx]
        if h1_idx - ema_slope_lookback < 0:
            _inc_diag("not_enough_h1")
            current_ts += timedelta(hours=1)
            continue
        ema_prev = h1_ema[h1_idx - ema_slope_lookback]
        if ema_prev is None:
            _inc_diag("not_enough_h1")
            current_ts += timedelta(hours=1)
            continue

        slope = ema_value - ema_prev
        distance = abs(h1_bar.close - ema_value)
        if distance < (min_trend_dist_atr * atr_value):
            _inc_diag("trend_fail")
            current_ts += timedelta(hours=1)
            continue

        if h1_bar.close > ema_value:
            if slope <= 0:
                _inc_diag("trend_fail")
                current_ts += timedelta(hours=1)
                continue
            trend = "long"
        elif h1_bar.close < ema_value:
            if slope >= 0:
                _inc_diag("trend_fail")
                current_ts += timedelta(hours=1)
                continue
            trend = "short"
        else:
            _inc_diag("trend_fail")
            current_ts += timedelta(hours=1)
            continue

        pullback = _pullback_bars(h1_bars, h1_idx, pullback_candles)
        if not pullback:
            _inc_diag("no_pullback")
            current_ts += timedelta(hours=1)
            continue

        pullback_high = max(pb.high for pb in pullback)
        pullback_low = min(pb.low for pb in pullback)
        pullback_depth = pullback_high - pullback_low
        if pullback_depth < (pullback_min_atr * atr_value):
            _inc_diag("pullback_fail")
            current_ts += timedelta(hours=1)
            continue

        pullback_start_time = pullback[0].timestamp
        pullback_end_time = pullback[-1].timestamp + timedelta(hours=1)
        m5_pullback = [
            bar for bar in all_m5 if pullback_start_time <= bar.timestamp < pullback_end_time
        ]
        if not m5_pullback:
            _inc_diag("m5_window_empty")
            _inc_diag("no_m5_entry")
            current_ts += timedelta(hours=1)
            continue

        last_trade_time = state.get("last_trade_h1_time")
        if cooldown_h1_bars > 0 and last_trade_time is not None:
            cooldown_until = last_trade_time + timedelta(hours=cooldown_h1_bars)
            if h1_bar.timestamp < cooldown_until:
                _inc_diag("cooldown")
                current_ts += timedelta(hours=1)
                continue

        if trend == "long":
            if not all(pb.close < pb.open for pb in pullback):
                _inc_diag("no_pullback")
                current_ts += timedelta(hours=1)
                continue
        else:
            if not all(pb.close > pb.open for pb in pullback):
                _inc_diag("no_pullback")
                current_ts += timedelta(hours=1)
                continue

        entry_price = None
        stop_price = None
        sl_pips = None
        entry_time = None
        minutes_to_time_exit = None
        m5_entry_rule = None
        trigger_level = None
        trigger_tier = None
        scan_start = pullback_end_time - timedelta(minutes=30)
        scan_end = current_ts
        scan_bars = [
            bar for bar in all_m5 if scan_start <= bar.timestamp <= scan_end
        ]
        if not scan_bars:
            _inc_diag("m5_break_not_found")
            _inc_diag("no_m5_entry")
            current_ts += timedelta(hours=1)
            continue

        recent_start = pullback_end_time - timedelta(minutes=60)
        recent_window = [bar for bar in m5_pullback if bar.timestamp >= recent_start]
        if not recent_window:
            recent_window = m5_pullback

        if trend == "long":
            trigger1 = max(bar.high for bar in recent_window)
        else:
            trigger1 = min(bar.low for bar in recent_window)

        for bar in scan_bars:
            if trend == "long":
                if bar.close <= trigger1:
                    continue
                entry_candidate = bar.timestamp
                candidate_ts = entry_candidate if entry_candidate.tzinfo else entry_candidate.replace(tzinfo=timezone.utc)
                forced_exit = datetime(
                    candidate_ts.year,
                    candidate_ts.month,
                    candidate_ts.day,
                    23,
                    55,
                    tzinfo=timezone.utc,
                )
                minutes_left = max(0.0, (forced_exit - candidate_ts).total_seconds() / 60.0)
                if minutes_left < min_minutes_before_exit:
                    _inc_diag("entry_too_late")
                    continue
                entry_price = bar.close
                stop_price = pullback_low
                sl_pips = (entry_price - stop_price) / pip
                entry_time = bar.timestamp
                minutes_to_time_exit = minutes_left
                m5_entry_rule = "tier1_close_break_recent_60m_highlow"
                trigger_level = trigger1
                trigger_tier = 1
                break
            else:
                if bar.close >= trigger1:
                    continue
                entry_candidate = bar.timestamp
                candidate_ts = entry_candidate if entry_candidate.tzinfo else entry_candidate.replace(tzinfo=timezone.utc)
                forced_exit = datetime(
                    candidate_ts.year,
                    candidate_ts.month,
                    candidate_ts.day,
                    23,
                    55,
                    tzinfo=timezone.utc,
                )
                minutes_left = max(0.0, (forced_exit - candidate_ts).total_seconds() / 60.0)
                if minutes_left < min_minutes_before_exit:
                    _inc_diag("entry_too_late")
                    continue
                entry_price = bar.close
                stop_price = pullback_high
                sl_pips = (stop_price - entry_price) / pip
                entry_time = bar.timestamp
                minutes_to_time_exit = minutes_left
                m5_entry_rule = "tier1_close_break_recent_60m_highlow"
                trigger_level = trigger1
                trigger_tier = 1
                break

        if entry_price is None:
            if trend == "long":
                trigger2 = max(bar.close for bar in m5_pullback)
            else:
                trigger2 = min(bar.close for bar in m5_pullback)

            for bar in scan_bars:
                if trend == "long":
                    if bar.close <= trigger2:
                        continue
                    entry_candidate = bar.timestamp
                    candidate_ts = entry_candidate if entry_candidate.tzinfo else entry_candidate.replace(tzinfo=timezone.utc)
                    forced_exit = datetime(
                        candidate_ts.year,
                        candidate_ts.month,
                        candidate_ts.day,
                        23,
                        55,
                        tzinfo=timezone.utc,
                    )
                    minutes_left = max(0.0, (forced_exit - candidate_ts).total_seconds() / 60.0)
                    if minutes_left < min_minutes_before_exit:
                        _inc_diag("entry_too_late")
                        continue
                    entry_price = bar.close
                    stop_price = pullback_low
                    sl_pips = (entry_price - stop_price) / pip
                    entry_time = bar.timestamp
                    minutes_to_time_exit = minutes_left
                    m5_entry_rule = "tier2_close_break_pullback_close_level"
                    trigger_level = trigger2
                    trigger_tier = 2
                    break
                else:
                    if bar.close >= trigger2:
                        continue
                    entry_candidate = bar.timestamp
                    candidate_ts = entry_candidate if entry_candidate.tzinfo else entry_candidate.replace(tzinfo=timezone.utc)
                    forced_exit = datetime(
                        candidate_ts.year,
                        candidate_ts.month,
                        candidate_ts.day,
                        23,
                        55,
                        tzinfo=timezone.utc,
                    )
                    minutes_left = max(0.0, (forced_exit - candidate_ts).total_seconds() / 60.0)
                    if minutes_left < min_minutes_before_exit:
                        _inc_diag("entry_too_late")
                        continue
                    entry_price = bar.close
                    stop_price = pullback_high
                    sl_pips = (stop_price - entry_price) / pip
                    entry_time = bar.timestamp
                    minutes_to_time_exit = minutes_left
                    m5_entry_rule = "tier2_close_break_pullback_close_level"
                    trigger_level = trigger2
                    trigger_tier = 2
                    break

        if entry_price is None or stop_price is None or sl_pips is None or entry_time is None:
            _inc_diag("m5_break_not_found")
            _inc_diag("no_m5_entry")
            current_ts += timedelta(hours=1)
            continue

        if sl_pips < min_sl_pips or sl_pips > max_sl_pips:
            _inc_diag("sl_bounds")
            current_ts += timedelta(hours=1)
            continue

        risk_price = abs(entry_price - stop_price)
        if atr_value <= 0:
            _inc_diag("atr_invalid")
            return []
        sl_atr = risk_price / atr_value
        if sl_atr > max_sl_atr or sl_atr < min_sl_atr:
            _inc_diag("sl_atr_bounds")
            current_ts += timedelta(hours=1)
            continue

        if trend == "long":
            target_price = entry_price + (tp_r * (entry_price - stop_price))
        else:
            target_price = entry_price - (tp_r * (stop_price - entry_price))

        meta: dict[str, float | int | str] = {
            "h1_trend": trend,
            "h1_pullback_candles": pullback_candles,
            "sl_pips": sl_pips,
            "h1_atr": atr_value,
            "trend_dist_atr": distance / atr_value,
            "trend_slope": slope,
            "trend_slope_lookback": ema_slope_lookback,
            "min_trend_dist_atr": min_trend_dist_atr,
            "pullback_depth_atr": pullback_depth / atr_value,
            "cooldown_h1_bars": cooldown_h1_bars,
            "sl_atr": sl_atr,
            "max_sl_atr": max_sl_atr,
            "min_sl_atr": min_sl_atr,
            "m5_trigger_level": trigger_level,
            "m5_entry_rule": m5_entry_rule,
            "m5_trigger_tier": trigger_tier,
            "recent_window_len": len(recent_window),
            "minutes_to_time_exit": minutes_to_time_exit,
            "v12_diag_snapshot": dict(V12_DIAG),
        }
        trade = Trade(
            direction=trend,
            entry_time=entry_time,
            entry_price=entry_price,
            stop_price=stop_price,
            target_price=target_price,
            meta=meta,
        )
        _inc_diag("emitted")
        state["last_trade_h1_time"] = h1_bar.timestamp
        return [trade][:max_trades]

    return []
