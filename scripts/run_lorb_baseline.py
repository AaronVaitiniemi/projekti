from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars
from src.opening_range_analytics import compute_opening_range_features
from src.trading_types import BarRecord

LONDON_TZ = ZoneInfo("Europe/London")
PIP_SIZE = 0.0001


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
    tp_reached_after_sl: bool | None
    extra_excursion_r: float | None


def _london_dt(day: date, t: time) -> datetime:
    return datetime.combine(day, t).replace(tzinfo=LONDON_TZ)


def _or_window(day: date) -> tuple[datetime, datetime]:
    start = _london_dt(day, time(hour=8))
    end = start + timedelta(minutes=15)
    return start, end


def _eval_end(day: date) -> datetime:
    return _london_dt(day, time(hour=12))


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


def _atr_14(bars: list[BarRecord]) -> float | None:
    if len(bars) < 15:
        return None
    trs: list[float] = []
    for i in range(1, 15):
        prev_close = bars[i - 1].close
        high = bars[i].high
        low = bars[i].low
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        trs.append(tr)
    if not trs:
        return None
    return sum(trs) / len(trs)


def _trade_for_day(
    bars: list[BarRecord],
    day: date,
    or_pct_adr: float | None,
    threshold: float | None,
) -> TradeResult | None:
    or_start, or_end = _or_window(day)
    eval_end = _eval_end(day)

    or_bars = []
    eval_bars = []
    for bar in bars:
        local_ts = bar.timestamp.astimezone(LONDON_TZ)
        if or_start <= local_ts < or_end:
            or_bars.append(bar)
        elif or_end <= local_ts < eval_end:
            eval_bars.append(bar)

    if not or_bars or not eval_bars:
        return None
    if threshold is not None:
        if or_pct_adr is None or or_pct_adr > threshold:
            return None

    or_high = max(bar.high for bar in or_bars)
    or_low = min(bar.low for bar in or_bars)

    entry_bar = None
    side = None
    for bar in eval_bars:
        if bar.close > or_high:
            entry_bar = bar
            side = "long"
            break
        if bar.close < or_low:
            entry_bar = bar
            side = "short"
            break

    if entry_bar is None or side is None:
        return None

    pre_entry_bars = [b for b in bars if b.timestamp <= entry_bar.timestamp]
    atr = _atr_14(pre_entry_bars)
    if atr is None:
        return None

    stop_distance = 1.2 * atr
    if side == "long":
        stop_price = entry_bar.close - stop_distance
        risk = stop_distance
        target_price = entry_bar.close + (1.5 * stop_distance)
    else:
        stop_price = entry_bar.close + stop_distance
        risk = stop_distance
        target_price = entry_bar.close - (1.5 * stop_distance)

    if risk <= 0:
        return None

    post_entry = [b for b in eval_bars if b.timestamp >= entry_bar.timestamp]
    exit_time, exit_price, exit_reason = _simulate_trade(
        side, entry_bar.close, stop_price, target_price, post_entry
    )

    pnl = exit_price - entry_bar.close if side == "long" else entry_bar.close - exit_price
    result_r = pnl / risk
    tp_reached_after_sl = None
    extra_excursion_r = None
    if exit_reason == "sl":
        after_sl = [b for b in eval_bars if b.timestamp > exit_time]
        if after_sl:
            if side == "long":
                tp_reached_after_sl = any(b.high >= target_price for b in after_sl)
                worst_low = min(b.low for b in after_sl)
                extra_excursion_r = max(0.0, (stop_price - worst_low) / risk)
            else:
                tp_reached_after_sl = any(b.low <= target_price for b in after_sl)
                worst_high = max(b.high for b in after_sl)
                extra_excursion_r = max(0.0, (worst_high - stop_price) / risk)
        else:
            tp_reached_after_sl = False
            extra_excursion_r = 0.0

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
        tp_reached_after_sl=tp_reached_after_sl,
        extra_excursion_r=extra_excursion_r,
    )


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


def run_backtest(dataset_path: Path, filter_q1: bool = False) -> list[TradeResult]:
    bars = load_bars(dataset_path)
    grouped = group_bars_by_london_date(bars)
    days = sorted(grouped.items(), key=lambda item: item[0])

    or_pct_by_day: dict[date, float | None] = {}
    or_pct_values: list[float] = []
    for day, _bars in days:
        row = compute_opening_range_features(days, day, or_minutes=15)
        or_pct = row.get("or_pct_adr") if row else None
        or_pct_by_day[day] = or_pct
        if or_pct is not None:
            or_pct_values.append(or_pct)

    threshold = _percentile(or_pct_values, 0.25) if filter_q1 else None

    results: list[TradeResult] = []
    for day, day_bars in days:
        trade = _trade_for_day(day_bars, day, or_pct_by_day.get(day), threshold)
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
    losing_trades = [tr for tr in results if tr.exit_reason == "sl"]
    losing_count = len(losing_trades)
    tp_after_sl = sum(1 for tr in losing_trades if tr.tp_reached_after_sl)
    pct_tp_after_sl = (tp_after_sl / losing_count) * 100.0 if losing_count else 0.0
    extra_excursions = [tr.extra_excursion_r for tr in losing_trades if tr.extra_excursion_r is not None]
    avg_extra_excursion = sum(extra_excursions) / len(extra_excursions) if extra_excursions else 0.0

    print("LORB baseline (OR15) summary")
    print(f"Trades: {trades}")
    print(f"Winrate: {winrate:.2f}%")
    print(f"Avg R: {avg_r:.4f}")
    print(f"Profit Factor: {pf:.3f}" if pf is not None else "Profit Factor: n/a")
    print(f"Max DD (R): {max_dd:.2f}")
    print(f"% losing trades reaching TP later: {pct_tp_after_sl:.2f}%")
    print(f"Avg extra excursion after stop (R): {avg_extra_excursion:.3f}")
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
    parser = argparse.ArgumentParser(description="Run LORB baseline backtest")
    parser.add_argument("--dataset", choices=["full", "dev"], default="full")
    parser.add_argument("--filter_q1", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    dataset_path = Path("data") / f"EURUSD_M5_{args.dataset}.csv"
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")
    results = run_backtest(dataset_path, filter_q1=args.filter_q1)
    _print_summary(results)


if __name__ == "__main__":
    main()
