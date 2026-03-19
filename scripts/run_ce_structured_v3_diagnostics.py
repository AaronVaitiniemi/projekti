from __future__ import annotations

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
class TradeDiag:
    day: date
    result_r: float
    adr_20: float
    first_break_minutes: int
    first_break_ratio: float
    pullback_depth: float
    pullback_minutes: int
    weekday: str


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
) -> float:
    for bar in bars:
        high = bar.high
        low = bar.low
        if side == "long":
            sl_hit = low <= stop_price
            tp_hit = high >= target_price
            if sl_hit and tp_hit:
                return -1.0
            if sl_hit:
                return -1.0
            if tp_hit:
                return 2.0
        else:
            sl_hit = high >= stop_price
            tp_hit = low <= target_price
            if sl_hit and tp_hit:
                return -1.0
            if sl_hit:
                return -1.0
            if tp_hit:
                return 2.0
    # time exit at last close
    last = None
    for last in bars:
        pass
    if last is None:
        return 0.0
    pnl = last.close - entry_price if side == "long" else entry_price - last.close
    risk = abs(entry_price - stop_price)
    return pnl / risk if risk > 0 else 0.0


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


def _median(values: list[float]) -> float | None:
    return _percentile(values, 0.5)


def _profit_factor(rs: list[float]) -> float | None:
    gains = sum(r for r in rs if r > 0)
    losses = sum(-r for r in rs if r < 0)
    if losses <= 0:
        return None
    return gains / losses


def _winrate(rs: list[float]) -> float:
    if not rs:
        return 0.0
    wins = sum(1 for r in rs if r > 0)
    return (wins / len(rs)) * 100.0


def _avg_r(rs: list[float]) -> float:
    if not rs:
        return 0.0
    return sum(rs) / len(rs)


def _summarize(rs: list[float]) -> dict[str, float | int | None]:
    return {
        "trades": len(rs),
        "winrate": _winrate(rs),
        "avg_r": _avg_r(rs),
        "pf": _profit_factor(rs),
    }


def _print_segment(title: str, buckets: dict[str, list[float]]) -> None:
    print(title)
    print("segment | trades | winrate | avg_r | pf")
    print("-" * 60)
    for label in sorted(buckets):
        stats = _summarize(buckets[label])
        pf_str = "n/a" if stats["pf"] is None else f"{stats['pf']:.3f}"
        print(
            f"{label} | {stats['trades']} | {stats['winrate']:.2f}% | "
            f"{stats['avg_r']:.4f} | {pf_str}"
        )
    print()


def main() -> None:
    dataset_path = Path("data") / "EURUSD_M5_full.csv"
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")

    bars = load_bars(dataset_path)
    grouped = group_bars_by_london_date(bars)
    days = sorted(grouped.items(), key=lambda item: item[0])
    adr_lookup = compute_daily_adr_pips(days)

    comp_pct_values: list[float] = []
    for day, day_bars in days:
        comp_bars = _window_bars(day_bars, day, time(hour=6), time(hour=8))
        if not comp_bars:
            continue
        comp_high = max(b.high for b in comp_bars)
        comp_low = min(b.low for b in comp_bars)
        comp_range = comp_high - comp_low
        if comp_range <= 0:
            continue
        comp_range_pips = comp_range / 0.0001
        adr = adr_lookup.get(day)
        comp_pct = (comp_range_pips / adr) if adr else None
        if comp_pct is not None:
            comp_pct_values.append(comp_pct)

    q1_cut = _percentile(comp_pct_values, 0.25)
    if q1_cut is None:
        print("Unable to compute Q1.")
        return

    adr_values = [v for v in adr_lookup.values() if v is not None]
    adr_median = _median(adr_values) if adr_values else None

    diags: list[TradeDiag] = []
    for day, day_bars in days:
        comp_bars = _window_bars(day_bars, day, time(hour=6), time(hour=8))
        exp_bars = _window_bars(day_bars, day, time(hour=8), time(hour=12))
        if not comp_bars or not exp_bars:
            continue

        comp_high = max(b.high for b in comp_bars)
        comp_low = min(b.low for b in comp_bars)
        comp_range = comp_high - comp_low
        if comp_range <= 0:
            continue

        comp_range_pips = comp_range / 0.0001
        adr = adr_lookup.get(day)
        comp_pct = (comp_range_pips / adr) if adr else None
        if comp_pct is None or comp_pct > q1_cut:
            continue

        first_break_idx = None
        first_break_side = None
        for idx, bar in enumerate(exp_bars):
            up = bar.high > comp_high
            dn = bar.low < comp_low
            if up and dn:
                first_break_idx = idx
                first_break_side = "up"
                break
            if up:
                first_break_idx = idx
                first_break_side = "up"
                break
            if dn:
                first_break_idx = idx
                first_break_side = "down"
                break

        if first_break_idx is None or first_break_side is None:
            continue

        first_break_bar = exp_bars[first_break_idx]
        first_break_ratio = (first_break_bar.high - first_break_bar.low) / comp_range
        first_break_minutes = int(
            (first_break_bar.timestamp.astimezone(LONDON_TZ) - _london_dt(day, time(hour=8))).total_seconds() // 60
        )

        pullback_level = comp_high - (0.5 * comp_range) if first_break_side == "up" else comp_low + (0.5 * comp_range)

        pullback_idx = None
        pullback_extreme = None
        for i in range(first_break_idx + 1, len(exp_bars)):
            bar = exp_bars[i]
            if first_break_side == "up":
                if bar.low <= pullback_level:
                    pullback_idx = i
                    pullback_extreme = bar.low
                    break
            else:
                if bar.high >= pullback_level:
                    pullback_idx = i
                    pullback_extreme = bar.high
                    break

        if pullback_idx is None or pullback_extreme is None:
            continue

        pullback_bar = exp_bars[pullback_idx]
        pullback_minutes = int(
            (pullback_bar.timestamp.astimezone(LONDON_TZ) - first_break_bar.timestamp.astimezone(LONDON_TZ)).total_seconds()
            // 60
        )

        if first_break_side == "up":
            pullback_depth = (comp_high - pullback_extreme) / comp_range
            swing_level = max(b.high for b in exp_bars[: pullback_idx + 1])
            entry_idx = None
            for i in range(pullback_idx + 1, len(exp_bars)):
                if exp_bars[i].high > swing_level:
                    entry_idx = i
                    break
            if entry_idx is None:
                continue
            entry_bar = exp_bars[entry_idx]
            side = "long"
            stop_price = pullback_extreme
            risk = entry_bar.close - stop_price
            target_price = entry_bar.close + (2.0 * risk)
        else:
            pullback_depth = (pullback_extreme - comp_low) / comp_range
            swing_level = min(b.low for b in exp_bars[: pullback_idx + 1])
            entry_idx = None
            for i in range(pullback_idx + 1, len(exp_bars)):
                if exp_bars[i].low < swing_level:
                    entry_idx = i
                    break
            if entry_idx is None:
                continue
            entry_bar = exp_bars[entry_idx]
            side = "short"
            stop_price = pullback_extreme
            risk = stop_price - entry_bar.close
            target_price = entry_bar.close - (2.0 * risk)

        if risk <= 0:
            continue

        post_entry = [b for b in exp_bars if b.timestamp >= entry_bar.timestamp]
        result_r = _simulate_trade(side, entry_bar.close, stop_price, target_price, post_entry)

        diags.append(
            TradeDiag(
                day=day,
                result_r=result_r,
                adr_20=adr,
                first_break_minutes=first_break_minutes,
                first_break_ratio=first_break_ratio,
                pullback_depth=pullback_depth,
                pullback_minutes=pullback_minutes,
                weekday=day.strftime("%a"),
            )
        )

    if not diags:
        print("No trades to summarize.")
        return

    ratios = [d.first_break_ratio for d in diags]
    ratio_q1 = _percentile(ratios, 0.25)
    ratio_q2 = _percentile(ratios, 0.50)
    ratio_q3 = _percentile(ratios, 0.75)

    depths = [d.pullback_depth for d in diags]
    depth_q1 = _percentile(depths, 0.25)
    depth_q2 = _percentile(depths, 0.50)
    depth_q3 = _percentile(depths, 0.75)

    weekday_buckets: dict[str, list[float]] = {}
    adr_buckets: dict[str, list[float]] = {"adr_below_med": [], "adr_above_med": []}
    first_break_time_buckets: dict[str, list[float]] = {"<=10m": [], ">10m": []}
    ratio_buckets: dict[str, list[float]] = {"Q1": [], "Q2": [], "Q3": [], "Q4": []}
    depth_buckets: dict[str, list[float]] = {"Q1": [], "Q2": [], "Q3": [], "Q4": []}
    pullback_time_buckets: dict[str, list[float]] = {"0-15m": [], "15-30m": [], "30-60m": []}

    for d in diags:
        weekday_buckets.setdefault(d.weekday, []).append(d.result_r)

        if adr_median is not None and d.adr_20 is not None:
            if d.adr_20 >= adr_median:
                adr_buckets["adr_above_med"].append(d.result_r)
            else:
                adr_buckets["adr_below_med"].append(d.result_r)

        if d.first_break_minutes <= 10:
            first_break_time_buckets["<=10m"].append(d.result_r)
        else:
            first_break_time_buckets[">10m"].append(d.result_r)

        if ratio_q1 is not None and ratio_q2 is not None and ratio_q3 is not None:
            if d.first_break_ratio <= ratio_q1:
                ratio_buckets["Q1"].append(d.result_r)
            elif d.first_break_ratio <= ratio_q2:
                ratio_buckets["Q2"].append(d.result_r)
            elif d.first_break_ratio <= ratio_q3:
                ratio_buckets["Q3"].append(d.result_r)
            else:
                ratio_buckets["Q4"].append(d.result_r)

        if depth_q1 is not None and depth_q2 is not None and depth_q3 is not None:
            if d.pullback_depth <= depth_q1:
                depth_buckets["Q1"].append(d.result_r)
            elif d.pullback_depth <= depth_q2:
                depth_buckets["Q2"].append(d.result_r)
            elif d.pullback_depth <= depth_q3:
                depth_buckets["Q3"].append(d.result_r)
            else:
                depth_buckets["Q4"].append(d.result_r)

        if 0 <= d.pullback_minutes < 15:
            pullback_time_buckets["0-15m"].append(d.result_r)
        elif 15 <= d.pullback_minutes < 30:
            pullback_time_buckets["15-30m"].append(d.result_r)
        elif 30 <= d.pullback_minutes <= 60:
            pullback_time_buckets["30-60m"].append(d.result_r)

    _print_segment("Segment: Day of week", weekday_buckets)
    _print_segment("Segment: ADR above/below median", adr_buckets)
    _print_segment("Segment: First break <=10m vs >10m", first_break_time_buckets)
    _print_segment("Segment: First break range/comp_range ratio quartiles", ratio_buckets)
    _print_segment("Segment: Pullback depth quartiles", depth_buckets)
    _print_segment("Segment: Time-to-pullback buckets", pullback_time_buckets)


if __name__ == "__main__":
    main()
