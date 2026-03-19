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


def _minutes_from_trade_start(entry_time: datetime) -> int:
    trade_start = datetime.combine(entry_time.date(), TRADE_WINDOW.start, entry_time.tzinfo)
    return int((entry_time - trade_start).total_seconds() // 60)


def _build_trade(
    *,
    direction: str,
    entry_bar: BarRecord,
    stop_price: float,
    tp_r: float,
    range_pips: float,
    sweep_size_pips: float,
    reclaim_bars: int,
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
        "as_range_pips": range_pips,
        "sweep_size_pips": sweep_size_pips,
        "reclaim_bars": reclaim_bars,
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
    pip = _pip_size(cfg)
    lookback = max(1, _cfg_int(cfg, "MICRO_LOOKBACK_BARS", 3))
    range_min = _cfg_float(cfg, "MICRO_RANGE_MIN_PIPS", 2.0)
    range_max = _cfg_float(cfg, "MICRO_RANGE_MAX_PIPS", 10.0)
    sweep_pips = _cfg_float(cfg, "SWEEP_PIPS", 1.0)
    reclaim_bars_max = max(1, _cfg_int(cfg, "MICRO_RECLAIM_BARS", 2))
    sl_buffer_pips = _cfg_float(cfg, "SL_BUFFER_PIPS", 2.0)
    tp_r = _cfg_float(cfg, "TP_R", 1.0)
    cooldown_bars = max(0, _cfg_int(cfg, "COOLDOWN_BARS", 0))
    max_trades = max(1, _cfg_int(cfg, "MAX_TRADES_PER_DAY", 1))
    min_entry_minutes = _cfg_int(cfg, "MIN_ENTRY_MINUTES_FROM_TRADE_START", 30)

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)
    trades: list[Trade] = []
    last_entry_idx: int | None = None

    pending_short: dict | None = None
    pending_long: dict | None = None

    def entry_is_allowed(entry_idx: int, entry_bar: BarRecord) -> bool:
        if _minutes_from_trade_start(entry_bar.timestamp) < min_entry_minutes:
            return False
        if last_entry_idx is None:
            return True
        return (entry_idx - last_entry_idx) > cooldown_bars

    def try_reclaim(
        *,
        pending: dict | None,
        entry_idx: int,
        entry_bar: BarRecord,
        direction: str,
    ) -> tuple[Trade | None, dict | None]:
        if pending is None:
            return None, None
        bars_since = entry_idx - pending["sweep_idx"] + 1
        if bars_since > reclaim_bars_max:
            return None, None

        if direction == "short":
            if entry_bar.close <= pending["r_high"]:
                if not entry_is_allowed(entry_idx, entry_bar):
                    return None, None
                stop_price = pending["sweep_extreme"] + (sl_buffer_pips * pip)
                trade = _build_trade(
                    direction="short",
                    entry_bar=entry_bar,
                    stop_price=stop_price,
                    tp_r=tp_r,
                    range_pips=pending["range_pips"],
                    sweep_size_pips=pending["sweep_size_pips"],
                    reclaim_bars=bars_since,
                )
                return trade, None
            return None, pending

        if entry_bar.close >= pending["r_low"]:
            if not entry_is_allowed(entry_idx, entry_bar):
                return None, None
            stop_price = pending["sweep_extreme"] - (sl_buffer_pips * pip)
            trade = _build_trade(
                direction="long",
                entry_bar=entry_bar,
                stop_price=stop_price,
                tp_r=tp_r,
                range_pips=pending["range_pips"],
                sweep_size_pips=pending["sweep_size_pips"],
                reclaim_bars=bars_since,
            )
            return trade, None
        return None, pending

    for i, bar in enumerate(london_bars):
        if len(trades) >= max_trades:
            break

        if pending_short is not None and bar.high > pending_short["sweep_extreme"]:
            pending_short["sweep_extreme"] = bar.high
            pending_short["sweep_size_pips"] = (bar.high - pending_short["r_high"]) / pip

        if pending_long is not None and bar.low < pending_long["sweep_extreme"]:
            pending_long["sweep_extreme"] = bar.low
            pending_long["sweep_size_pips"] = (pending_long["r_low"] - bar.low) / pip

        if i >= lookback:
            window = london_bars[i - lookback : i]
            r_high = max(item.high for item in window)
            r_low = min(item.low for item in window)
            range_pips = (r_high - r_low) / pip
            if range_min <= range_pips < range_max:
                if pending_short is None and bar.high >= r_high + (sweep_pips * pip):
                    pending_short = {
                        "sweep_idx": i,
                        "sweep_extreme": bar.high,
                        "r_high": r_high,
                        "r_low": r_low,
                        "range_pips": range_pips,
                        "sweep_size_pips": (bar.high - r_high) / pip,
                    }
                if pending_long is None and bar.low <= r_low - (sweep_pips * pip):
                    pending_long = {
                        "sweep_idx": i,
                        "sweep_extreme": bar.low,
                        "r_high": r_high,
                        "r_low": r_low,
                        "range_pips": range_pips,
                        "sweep_size_pips": (r_low - bar.low) / pip,
                    }

        trade, pending_short = try_reclaim(
            pending=pending_short, entry_idx=i, entry_bar=bar, direction="short"
        )
        if trade is not None:
            trades.append(trade)
            last_entry_idx = i
            pending_long = None
            continue

        trade, pending_long = try_reclaim(
            pending=pending_long, entry_idx=i, entry_bar=bar, direction="long"
        )
        if trade is not None:
            trades.append(trade)
            last_entry_idx = i
            pending_short = None

    return trades[:max_trades]
