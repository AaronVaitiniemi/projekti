"""Compute session levels and daily state for live trading."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Iterable

from src.data_service import group_bars_by_london_date
from src.sessions import ASIAN_SESSION, summarize_session
from src.trading_types import BarRecord


@dataclass(frozen=True)
class DayContext:
    trade_date: date
    day_candles: list[BarRecord]
    levels: dict[str, float]
    daily_state: dict


logger = logging.getLogger("tb1.live")


def _daily_stats(
    all_days: list[date],
    grouped: dict[date, list[BarRecord]],
    pip_size: float,
) -> tuple[list[float], list[float]]:
    daily_tr_pips: list[float] = []
    daily_range_pips: list[float] = []
    prev_close: float | None = None
    for day in all_days:
        bars = grouped.get(day) or []
        if not bars:
            daily_tr_pips.append(0.0)
            daily_range_pips.append(0.0)
            continue
        high = max(bar.high for bar in bars)
        low = min(bar.low for bar in bars)
        close = bars[-1].close
        daily_range = high - low
        if prev_close is None:
            true_range = daily_range
        else:
            true_range = max(daily_range, abs(high - prev_close), abs(low - prev_close))
        daily_range_pips.append(daily_range / pip_size)
        daily_tr_pips.append(true_range / pip_size)
        prev_close = close
    return daily_range_pips, daily_tr_pips


def _daily_tr_values(grouped: dict[date, list[BarRecord]]) -> list[float]:
    values: list[float] = []
    prev_close: float | None = None
    for day in sorted(grouped.keys()):
        bars = grouped.get(day) or []
        if not bars:
            continue
        high = max(bar.high for bar in bars)
        low = min(bar.low for bar in bars)
        close = bars[-1].close
        daily_range = high - low
        if prev_close is None:
            true_range = daily_range
        else:
            true_range = max(daily_range, abs(high - prev_close), abs(low - prev_close))
        values.append(true_range)
        prev_close = close
    return values


def _intraday_tr(bars: list[BarRecord], max_bars: int = 288) -> list[float]:
    if not bars:
        return []
    window = bars[-max_bars:]
    trs: list[float] = []
    prev_close: float | None = None
    for bar in window:
        if prev_close is None:
            tr = bar.high - bar.low
        else:
            tr = max(bar.high - bar.low, abs(bar.high - prev_close), abs(bar.low - prev_close))
        trs.append(tr)
        prev_close = bar.close
    return trs


def _rolling_average(values: list[float], lookback: int) -> list[float | None]:
    out: list[float | None] = []
    for i in range(len(values)):
        if i < lookback:
            out.append(None)
            continue
        window = values[i - lookback : i]
        if len(window) < lookback:
            out.append(None)
            continue
        out.append(sum(window) / float(len(window)))
    return out


def _compute_atr_pips(
    grouped: dict[date, list[BarRecord]],
    day_candles: list[BarRecord],
    pip_size: float,
) -> tuple[float, float]:
    daily_tr_values = _daily_tr_values(grouped)
    prior_day_tr = daily_tr_values[-2] if len(daily_tr_values) >= 2 else 0.0
    if len(daily_tr_values) >= 14:
        atr = sum(daily_tr_values[-14:]) / 14.0
        return atr / pip_size, prior_day_tr / pip_size
    if len(daily_tr_values) >= 3:
        atr = sum(daily_tr_values) / float(len(daily_tr_values))
        logger.info("ATR fallback used: daily_%s", len(daily_tr_values))
        return atr / pip_size, prior_day_tr / pip_size

    intraday_tr = _intraday_tr(day_candles, max_bars=288)
    if intraday_tr:
        atr = sum(intraday_tr) / float(len(intraday_tr))
        logger.info("ATR fallback used: intraday_288")
        return atr / pip_size, prior_day_tr / pip_size

    logger.info("ATR fallback used: insufficient_bars")
    return 0.0, prior_day_tr / pip_size


def build_day_context(
    bars: Iterable[BarRecord],
    trade_date: date,
    *,
    pip_size: float,
    atr_lookback_days: int = 14,
    vol_regime_lookback: int = 60,
) -> DayContext | None:
    grouped = group_bars_by_london_date(bars)
    if trade_date not in grouped:
        return None

    all_days = sorted(grouped.keys())
    daily_range_pips, daily_tr_pips = _daily_stats(all_days, grouped, pip_size)
    adr20_pips = _rolling_average(daily_range_pips, 20)
    atr_pips = _rolling_average(daily_tr_pips, max(1, atr_lookback_days))

    idx = all_days.index(trade_date)
    day_candles = grouped[trade_date]
    asia = summarize_session(trade_date, day_candles, ASIAN_SESSION)
    if asia is None:
        return None

    atr_value, prior_day_tr_pips = _compute_atr_pips(grouped, day_candles, pip_size)

    levels = {"AS_high": asia.high, "AS_low": asia.low}
    daily_state = {
        "prior_day_tr_pips": prior_day_tr_pips,
        "adr20_pips": adr20_pips[idx],
        "atr_pips": atr_value,
        "adr20_history_pips": [
            v for v in adr20_pips[max(0, idx - vol_regime_lookback) : idx] if v is not None
        ],
        "atr_history_pips": [
            v for v in atr_pips[max(0, idx - vol_regime_lookback) : idx] if v is not None
        ],
        "realized_r": 0.0,
    }

    return DayContext(
        trade_date=trade_date,
        day_candles=day_candles,
        levels=levels,
        daily_state=daily_state,
    )
