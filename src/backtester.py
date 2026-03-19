from __future__ import annotations

import csv
import inspect
import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable

from .data_service import group_bars_by_london_date, load_bars
from .execution import simulate_trade
from .pip_utils import pip_size_for_symbol
from .sessions import ASIAN_SESSION, summarize_session
from .strategy_asian_london import generate_trades_for_day
from .trading_types import BarRecord, Trade


@dataclass(frozen=True)
class TradeResult:
    date: date
    side: str
    entry_time: datetime
    entry_price: float
    sl: float | None
    tp: float | None
    exit_time: datetime | None
    exit_price: float | None
    exit_reason: str
    result_r: float
    as_range_pips: float
    sweep_size_pips: float
    reclaim_bars: int
    minutes_from_trade_start: int


def _safe_float(value: float | int | None) -> float:
    if value is None:
        return 0.0
    return float(value)


def _safe_int(value: float | int | None) -> int:
    if value is None:
        return 0
    return int(value)


def _pip_size(cfg: dict) -> float:
    if "PIP_SIZE" in cfg:
        return float(cfg["PIP_SIZE"])
    symbol = str(cfg.get("SYMBOL", os.environ.get("SYMBOL", ""))).upper()
    return pip_size_for_symbol(symbol)


def _cfg_int(cfg: dict, key: str, default: int) -> int:
    value = cfg.get(key, default)
    return int(value)


def _daily_stats(
    all_days: list[date],
    grouped: dict[date, list[BarRecord]],
    pip_size: float,
) -> tuple[list[float], list[float], list[float]]:
    daily_range_pips: list[float] = []
    daily_tr_pips: list[float] = []
    closes: list[float] = []
    prev_close: float | None = None

    for day in all_days:
        bars = grouped[day]
        if not bars:
            daily_range_pips.append(0.0)
            daily_tr_pips.append(0.0)
            closes.append(prev_close or 0.0)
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
        closes.append(close)
        prev_close = close

    return daily_range_pips, daily_tr_pips, closes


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


def _supports_daily_state(trade_generator: Callable) -> bool:
    try:
        return "daily_state" in inspect.signature(trade_generator).parameters
    except (TypeError, ValueError):
        return False

def _supports_history_bars(trade_generator: Callable) -> bool:
    try:
        return "history_bars" in inspect.signature(trade_generator).parameters
    except (TypeError, ValueError):
        return False

def _to_result(day: date, trade: Trade, day_candles: list[BarRecord], cfg: dict) -> TradeResult:
    candles_after_entry = [bar for bar in day_candles if bar.timestamp >= trade.entry_time]
    exit_time, exit_price, exit_reason = simulate_trade(trade, candles_after_entry, cfg)

    risk = abs(trade.entry_price - trade.stop_price) if trade.stop_price is not None else 0.0
    if risk > 0 and exit_price is not None:
        pnl = exit_price - trade.entry_price if trade.direction == "long" else trade.entry_price - exit_price
        result_r = pnl / risk
    else:
        result_r = 0.0

    return TradeResult(
        date=day,
        side=trade.direction,
        entry_time=trade.entry_time,
        entry_price=trade.entry_price,
        sl=trade.stop_price,
        tp=trade.target_price,
        exit_time=exit_time,
        exit_price=exit_price,
        exit_reason=exit_reason,
        result_r=result_r,
        as_range_pips=_safe_float(trade.meta.get("as_range_pips")),
        sweep_size_pips=_safe_float(trade.meta.get("sweep_size_pips")),
        reclaim_bars=_safe_int(trade.meta.get("reclaim_bars")),
        minutes_from_trade_start=_safe_int(trade.meta.get("minutes_from_trade_start")),
    )


def backtest_dataset(
    dataset_path: Path,
    cfg: dict | None = None,
    trade_generator: Callable[[list[BarRecord], dict, dict], list[Trade]] | None = None,
) -> tuple[list[TradeResult], date | None, date | None]:
    cfg = cfg or {}
    if trade_generator is None:
        trade_generator = generate_trades_for_day
    bars = load_bars(dataset_path)
    grouped = group_bars_by_london_date(bars)
    all_days = sorted(grouped.keys())
    if not all_days:
        return [], None, None

    results: list[TradeResult] = []
    pip_size = _pip_size(cfg)
    daily_range_pips, daily_tr_pips, _ = _daily_stats(all_days, grouped, pip_size)
    atr_lookback = max(1, _cfg_int(cfg, "ATR_LOOKBACK_DAYS", 14))
    vol_regime_lookback = max(3, _cfg_int(cfg, "VOL_REGIME_LOOKBACK_DAYS", 60))
    adr20_pips = _rolling_average(daily_range_pips, 20)
    atr_pips = _rolling_average(daily_tr_pips, atr_lookback)
    include_daily_state = _supports_daily_state(trade_generator)
    include_history_bars = _supports_history_bars(trade_generator)
    rolling_history: list[BarRecord] = []

    for i, day in enumerate(all_days):
        day_candles = grouped[day]
        if not day_candles:
            continue

        # rolling live-style history up to and including this day
        rolling_history.extend(day_candles)

        asia = summarize_session(day, day_candles, ASIAN_SESSION)
        if asia is None:
            continue

        levels = {
            "AS_high": asia.high,
            "AS_low": asia.low,
        }

        kwargs = {}
        if include_daily_state:
            kwargs["daily_state"] = {
                "prior_day_tr_pips": None if i == 0 else daily_tr_pips[i - 1],
                "adr20_pips": adr20_pips[i],
                "atr_pips": atr_pips[i],
                "adr20_history_pips": [
                    v
                    for v in adr20_pips[max(0, i - vol_regime_lookback) : i]
                    if v is not None
                ],
                "atr_history_pips": [
                    v
                    for v in atr_pips[max(0, i - vol_regime_lookback) : i]
                    if v is not None
                ],
            }

        if include_history_bars:
            kwargs["history_bars"] = rolling_history

        trades = trade_generator(day_candles, levels, cfg, **kwargs)

        for trade in trades:
            results.append(_to_result(day, trade, day_candles, cfg))

    results.sort(key=lambda item: item.entry_time)
    return results, all_days[0], all_days[-1]


def write_trades_csv(results: list[TradeResult], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "date",
                "side",
                "entry_time",
                "entry_price",
                "sl",
                "tp",
                "exit_time",
                "exit_price",
                "exit_reason",
                "result_r",
                "as_range_pips",
                "sweep_size_pips",
                "reclaim_bars",
                "minutes_from_trade_start",
            ],
        )
        writer.writeheader()
        for row in results:
            writer.writerow(
                {
                    "date": row.date.isoformat(),
                    "side": row.side,
                    "entry_time": row.entry_time.isoformat(),
                    "entry_price": f"{row.entry_price:.5f}",
                    "sl": "" if row.sl is None else f"{row.sl:.5f}",
                    "tp": "" if row.tp is None else f"{row.tp:.5f}",
                    "exit_time": "" if row.exit_time is None else row.exit_time.isoformat(),
                    "exit_price": "" if row.exit_price is None else f"{row.exit_price:.5f}",
                    "exit_reason": row.exit_reason,
                    "result_r": f"{row.result_r:.5f}",
                    "as_range_pips": f"{row.as_range_pips:.2f}",
                    "sweep_size_pips": f"{row.sweep_size_pips:.2f}",
                    "reclaim_bars": row.reclaim_bars,
                    "minutes_from_trade_start": row.minutes_from_trade_start,
                }
            )
