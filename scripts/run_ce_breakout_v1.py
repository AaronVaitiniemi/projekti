from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars
from src.opening_range_analytics import compute_daily_adr_pips
from src.trading_types import BarRecord

LONDON_TZ = ZoneInfo("Europe/London")


@dataclass(frozen=True)
class TradeResult:
    day: date
    side: str
    entry_time: datetime
    entry_price: float
    stop_price: float
    target_price: float
    exit_time: datetime
    exit_price: float
    exit_reason: str
    result_r: float


def _london_dt(day: date, t: time) -> datetime:
    return datetime.combine(day, t).replace(tzinfo=LONDON_TZ)


def _window_bars(bars: list[BarRecord], day: date, start: time, end: time) -> list[BarRecord]:
    start_dt = _london_dt(day, start)
    end_dt = _london_dt(day, end)
    return [b for b in bars if start_dt <= b.timestamp.astimezone(LONDON_TZ) < end_dt]


def _simulate_trade(
    side: str,
    entry_price: float,
    stop_price: float,
    target_price: float,
    bars: Iterable[BarRecord],
) -> tuple[datetime, float, str]:
    for bar in bars:
        high = bar.high
        low = bar.low
        if side == "long":
            sl_hit = low <= stop_price
            tp_hit = high >= target_price
            if sl_hit and tp_hit:
                return bar.timestamp, stop_price, "sl"
            if sl_hit:
                return bar.timestamp, stop_price, "sl"
            if tp_hit:
                return bar.timestamp, target_price, "tp"
        else:
            sl_hit = high >= stop_price
            tp_hit = low <= target_price
            if sl_hit and tp_hit:
                return bar.timestamp, stop_price, "sl"
            if sl_hit:
                return bar.timestamp, stop_price, "sl"
            if tp_hit:
                return bar.timestamp, target_price, "tp"
    last = None
    for last in bars:
        pass
    if last is None:
        raise ValueError("No bars to exit trade.")
    return last.timestamp, last.close, "time_exit"


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * pct
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    d0 = ordered[f] * (c - k)
    d1 = ordered[c] * (k - f)
    return d0 + d1


def _trade_for_day(
    day: date,
    day_bars: list[BarRecord],
    adr: float | None,
    threshold: float | None,
) -> TradeResult | None:
    comp_bars = _window_bars(day_bars, day, time(hour=6), time(hour=8))
    eval_bars = _window_bars(day_bars, day, time(hour=8), time(hour=12))
    if not comp_bars or not eval_bars:
        return None

    comp_high = max(b.high for b in comp_bars)
    comp_low = min(b.low for b in comp_bars)
    comp_range = comp_high - comp_low
    if comp_range <= 0:
        return None

    comp_range_pips = comp_range / 0.0001
    comp_pct_adr = (comp_range_pips / adr) if adr else None
    if threshold is not None:
        if comp_pct_adr is None or comp_pct_adr > threshold:
            return None

    entry_bar = None
    side = None
    for bar in eval_bars:
        if bar.close > comp_high:
            entry_bar = bar
            side = "long"
            break
        if bar.close < comp_low:
            entry_bar = bar
            side = "short"
            break

    if entry_bar is None or side is None:
        return None

    if side == "long":
        stop_price = comp_low
        risk = entry_bar.close - stop_price
        target_price = entry_bar.close + (2.0 * risk)
    else:
        stop_price = comp_high
        risk = stop_price - entry_bar.close
        target_price = entry_bar.close - (2.0 * risk)

    if risk <= 0:
        return None

    post_entry = [b for b in eval_bars if b.timestamp >= entry_bar.timestamp]
    exit_time, exit_price, exit_reason = _simulate_trade(
        side, entry_bar.close, stop_price, target_price, post_entry
    )

    pnl = exit_price - entry_bar.close if side == "long" else entry_bar.close - exit_price
    result_r = pnl / risk

    return TradeResult(
        day=day,
        side=side,
        entry_time=entry_bar.timestamp,
        entry_price=entry_bar.close,
        stop_price=stop_price,
        target_price=target_price,
        exit_time=exit_time,
        exit_price=exit_price,
        exit_reason=exit_reason,
        result_r=result_r,
    )


def run_backtest(dataset_path: Path) -> list[TradeResult]:
    bars = load_bars(dataset_path)
    grouped = group_bars_by_london_date(bars)
    days = sorted(grouped.items(), key=lambda item: item[0])
    adr_lookup = compute_daily_adr_pips(days)

    comp_pct_values: list[float] = []
    comp_pct_by_day: dict[date, float | None] = {}
    for day, day_bars in days:
        comp_bars = _window_bars(day_bars, day, time(hour=6), time(hour=8))
        if not comp_bars:
            comp_pct_by_day[day] = None
            continue
        comp_high = max(b.high for b in comp_bars)
        comp_low = min(b.low for b in comp_bars)
        comp_range = comp_high - comp_low
        if comp_range <= 0:
            comp_pct_by_day[day] = None
            continue
        comp_range_pips = comp_range / 0.0001
        adr = adr_lookup.get(day)
        comp_pct = (comp_range_pips / adr) if adr else None
        comp_pct_by_day[day] = comp_pct
        if comp_pct is not None:
            comp_pct_values.append(comp_pct)

    threshold = _percentile(comp_pct_values, 0.25)

    results: list[TradeResult] = []
    for day, day_bars in days:
        trade = _trade_for_day(day, day_bars, adr_lookup.get(day), threshold)
        if trade is not None:
            results.append(trade)
    return results


def _max_drawdown(results: list[TradeResult]) -> float:
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for trade in results:
        equity += trade.result_r
        if equity > peak:
            peak = equity
        dd = peak - equity
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _profit_factor(results: list[TradeResult]) -> float | None:
    gains = sum(tr.result_r for tr in results if tr.result_r > 0)
    losses = sum(-tr.result_r for tr in results if tr.result_r < 0)
    if losses <= 0:
        return None
    return gains / losses


def _winrate(results: list[TradeResult]) -> float:
    if not results:
        return 0.0
    wins = sum(1 for tr in results if tr.result_r > 0)
    return (wins / len(results)) * 100.0


def _avg_r(results: list[TradeResult]) -> float:
    if not results:
        return 0.0
    return sum(tr.result_r for tr in results) / len(results)


def _monthly_stats(results: list[TradeResult]) -> list[tuple[str, dict[str, float | int | None]]]:
    buckets: dict[str, list[TradeResult]] = {}
    for tr in results:
        month = tr.entry_time.astimezone(LONDON_TZ).strftime("%Y-%m")
        buckets.setdefault(month, []).append(tr)

    rows: list[tuple[str, dict[str, float | int | None]]] = []
    for month in sorted(buckets):
        trades = buckets[month]
        rows.append(
            (
                month,
                {
                    "trades": len(trades),
                    "winrate": _winrate(trades),
                    "avg_r": _avg_r(trades),
                    "pf": _profit_factor(trades),
                    "max_dd": _max_drawdown(trades),
                },
            )
        )
    return rows


def _print_summary(results: list[TradeResult]) -> None:
    trades = len(results)
    winrate = _winrate(results)
    avg_r = _avg_r(results)
    pf = _profit_factor(results)
    max_dd = _max_drawdown(results)

    print("CE breakout v1 summary")
    print(f"Trades: {trades}")
    print(f"Winrate: {winrate:.2f}%")
    print(f"Avg R: {avg_r:.4f}")
    print(f"Profit Factor: {pf:.3f}" if pf is not None else "Profit Factor: n/a")
    print(f"Max DD (R): {max_dd:.2f}")
    print()
    print("Monthly stats")
    print("month | trades | winrate | avg_r | pf | max_dd")
    print("-" * 62)
    for month, stats in _monthly_stats(results):
        pf_str = "n/a" if stats["pf"] is None else f"{stats['pf']:.3f}"
        print(
            f"{month} | {stats['trades']} | {stats['winrate']:.2f}% | "
            f"{stats['avg_r']:.4f} | {pf_str} | {stats['max_dd']:.2f}"
        )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run CE breakout v1 backtest")
    parser.add_argument("--dataset", choices=["full", "dev"], default="full")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    dataset_path = Path("data") / f"EURUSD_M5_{args.dataset}.csv"
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")
    results = run_backtest(dataset_path)
    _print_summary(results)


if __name__ == "__main__":
    main()
