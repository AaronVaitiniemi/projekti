from __future__ import annotations

import csv
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars
from src.opening_range_analytics import compute_daily_adr_pips
from src.trading_types import BarRecord

LONDON_TZ = ZoneInfo("Europe/London")
PIP_SIZE = 0.0001


def _london_dt(day: date, t: time) -> datetime:
    return datetime.combine(day, t).replace(tzinfo=LONDON_TZ)


def _window_bars(bars: list[BarRecord], day: date, start: time, end: time) -> list[BarRecord]:
    start_dt = _london_dt(day, start)
    end_dt = _london_dt(day, end)
    return [b for b in bars if start_dt <= b.timestamp.astimezone(LONDON_TZ) < end_dt]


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


def _minutes_between(a: datetime, b: datetime) -> int:
    return int((b - a).total_seconds() // 60)


def _first_hit_label(hit_times: dict[str, int | None]) -> str:
    times = {k: v for k, v in hit_times.items() if v is not None}
    if not times:
        return "none"
    min_time = min(times.values())
    winners = [k for k, v in times.items() if v == min_time]
    if len(winners) > 1:
        return "ambiguous"
    return winners[0]


def _hit_first_flags(hit_times: dict[str, int | None]) -> tuple[bool, bool]:
    plus_time = hit_times.get("1r")
    minus_time = hit_times.get("neg1r")
    hit_plus_first = False
    hit_minus_first = False
    if plus_time is not None:
        hit_plus_first = minus_time is None or plus_time < minus_time
    if minus_time is not None:
        hit_minus_first = plus_time is None or minus_time < plus_time
    return hit_plus_first, hit_minus_first


def _comp_pct_adr_quartile(value: float, q1: float, q2: float, q3: float) -> str:
    if value <= q1:
        return "Q1"
    if value <= q2:
        return "Q2"
    if value <= q3:
        return "Q3"
    return "Q4"


def _dominant_side(exp_bars: list[BarRecord], comp_high: float, comp_low: float) -> str:
    exp_high = max(b.high for b in exp_bars)
    exp_low = min(b.low for b in exp_bars)
    exp_up = (exp_high - comp_high) / PIP_SIZE
    exp_dn = (comp_low - exp_low) / PIP_SIZE
    return "up" if exp_up >= exp_dn else "down"


def _is_dominant_side(side: str, dominant: str) -> bool:
    if dominant == "up":
        return side == "long"
    if dominant == "down":
        return side == "short"
    return False


def _impulse_window(exp_bars: list[BarRecord], start_idx: int, max_minutes: int) -> list[BarRecord]:
    start_time = exp_bars[start_idx].timestamp
    cutoff = start_time + timedelta(minutes=max_minutes)
    window: list[BarRecord] = []
    for bar in exp_bars[start_idx:]:
        if bar.timestamp > cutoff:
            break
        window.append(bar)
    return window


def _empty_row(fieldnames: list[str], day: date) -> dict[str, object]:
    row: dict[str, object] = {name: "" for name in fieldnames}
    row["date"] = day.isoformat()
    return row


def _compute_trade_path(
    day: date,
    comp_high: float,
    comp_low: float,
    comp_range_pips: float,
    comp_pct_adr: float | None,
    comp_pct_adr_quartile: str,
    is_dominant_side: bool,
    first_break_time_min: int,
    pullback_time_min: int,
    impulse_pips: float,
    pullback_pct: float,
    entry_reason: str,
    side: str,
    entry_bar: BarRecord,
    stop_price: float,
    exp_bars: list[BarRecord],
) -> dict[str, object] | None:
    risk = abs(entry_bar.close - stop_price)
    if risk <= 0:
        return None

    post_entry = [b for b in exp_bars if b.timestamp >= entry_bar.timestamp]
    if not post_entry:
        return None

    entry_time = entry_bar.timestamp
    risk_pips = risk / PIP_SIZE

    mfe_r = 0.0
    mae_r = 0.0
    time_to_mfe = 0
    time_to_mae = 0

    hit_times: dict[str, int | None] = {
        "p5r": None,
        "1r": None,
        "1p5r": None,
        "2r": None,
        "neg1r": None,
    }

    for bar in post_entry:
        elapsed = _minutes_between(entry_time, bar.timestamp)
        if side == "long":
            mfe = (bar.high - entry_bar.close) / risk
            mae = (entry_bar.close - bar.low) / risk
            if mfe > mfe_r:
                mfe_r = mfe
                time_to_mfe = elapsed
            if mae > mae_r:
                mae_r = mae
                time_to_mae = elapsed

            if hit_times["p5r"] is None and bar.high >= entry_bar.close + 0.5 * risk:
                hit_times["p5r"] = elapsed
            if hit_times["1r"] is None and bar.high >= entry_bar.close + 1.0 * risk:
                hit_times["1r"] = elapsed
            if hit_times["1p5r"] is None and bar.high >= entry_bar.close + 1.5 * risk:
                hit_times["1p5r"] = elapsed
            if hit_times["2r"] is None and bar.high >= entry_bar.close + 2.0 * risk:
                hit_times["2r"] = elapsed
            if hit_times["neg1r"] is None and bar.low <= entry_bar.close - 1.0 * risk:
                hit_times["neg1r"] = elapsed
        else:
            mfe = (entry_bar.close - bar.low) / risk
            mae = (bar.high - entry_bar.close) / risk
            if mfe > mfe_r:
                mfe_r = mfe
                time_to_mfe = elapsed
            if mae > mae_r:
                mae_r = mae
                time_to_mae = elapsed

            if hit_times["p5r"] is None and bar.low <= entry_bar.close - 0.5 * risk:
                hit_times["p5r"] = elapsed
            if hit_times["1r"] is None and bar.low <= entry_bar.close - 1.0 * risk:
                hit_times["1r"] = elapsed
            if hit_times["1p5r"] is None and bar.low <= entry_bar.close - 1.5 * risk:
                hit_times["1p5r"] = elapsed
            if hit_times["2r"] is None and bar.low <= entry_bar.close - 2.0 * risk:
                hit_times["2r"] = elapsed
            if hit_times["neg1r"] is None and bar.high >= entry_bar.close + 1.0 * risk:
                hit_times["neg1r"] = elapsed

    last = post_entry[-1]
    if side == "long":
        final_r = (last.close - entry_bar.close) / risk
    else:
        final_r = (entry_bar.close - last.close) / risk

    hit_plus_1r_first, hit_minus_1r_first = _hit_first_flags(hit_times)

    return {
        "date": day.isoformat(),
        "side": side,
        "entry_time": entry_time.isoformat(),
        "entry_price": entry_bar.close,
        "stop_price": stop_price,
        "risk_pips": risk_pips,
        "comp_range_pips": comp_range_pips,
        "comp_pct_adr": comp_pct_adr,
        "comp_pct_adr_quartile": comp_pct_adr_quartile,
        "is_dominant_side": is_dominant_side,
        "first_break_time_min": first_break_time_min,
        "pullback_time_min": pullback_time_min,
        "impulse_pips": impulse_pips,
        "pullback_pct": pullback_pct,
        "entry_reason": entry_reason,
        "mfe_r": mfe_r,
        "mae_r": mae_r,
        "time_to_mfe_min": time_to_mfe,
        "time_to_mae_min": time_to_mae,
        "hit_p5r": hit_times["p5r"] is not None,
        "hit_1r": hit_times["1r"] is not None,
        "hit_1p5r": hit_times["1p5r"] is not None,
        "hit_2r": hit_times["2r"] is not None,
        "hit_neg1r": hit_times["neg1r"] is not None,
        "time_to_1r_min": hit_times["1r"],
        "time_to_neg1r_min": hit_times["neg1r"],
        "hit_plus_1r_first": hit_plus_1r_first,
        "hit_minus_1r_first": hit_minus_1r_first,
        "first_hit": _first_hit_label(hit_times),
        "final_r_at_12": final_r,
    }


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
        comp_range_pips = comp_range / PIP_SIZE
        adr = adr_lookup.get(day)
        comp_pct = (comp_range_pips / adr) if adr else None
        if comp_pct is not None:
            comp_pct_values.append(comp_pct)

    q1_cut = _percentile(comp_pct_values, 0.25)
    q2_cut = _percentile(comp_pct_values, 0.50)
    q3_cut = _percentile(comp_pct_values, 0.75)
    if q1_cut is None or q2_cut is None or q3_cut is None:
        raise SystemExit("Unable to compute quartile thresholds.")

    output_path = Path("out") / "ce_paths_full.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "date",
        "side",
        "entry_time",
        "entry_price",
        "stop_price",
        "risk_pips",
        "comp_range_pips",
        "comp_pct_adr",
        "comp_pct_adr_quartile",
        "is_dominant_side",
        "first_break_time_min",
        "pullback_time_min",
        "impulse_pips",
        "pullback_pct",
        "entry_reason",
        "mfe_r",
        "mae_r",
        "time_to_mfe_min",
        "time_to_mae_min",
        "hit_p5r",
        "hit_1r",
        "hit_1p5r",
        "hit_2r",
        "hit_neg1r",
        "time_to_1r_min",
        "time_to_neg1r_min",
        "hit_plus_1r_first",
        "hit_minus_1r_first",
        "first_hit",
        "final_r_at_12",
        "skip_reason",
    ]

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        skip_reason_counts: dict[str, int] = {}
        for day, day_bars in days:
            row = _empty_row(fieldnames, day)
            comp_bars = _window_bars(day_bars, day, time(hour=6), time(hour=8))
            exp_bars = _window_bars(day_bars, day, time(hour=8), time(hour=12))
            if not comp_bars:
                row["skip_reason"] = "missing_comp_bars"
                writer.writerow(row)
                skip_reason_counts["missing_comp_bars"] = skip_reason_counts.get("missing_comp_bars", 0) + 1
                continue

            comp_high = max(b.high for b in comp_bars)
            comp_low = min(b.low for b in comp_bars)
            comp_range = comp_high - comp_low
            if comp_range <= 0:
                row["skip_reason"] = "invalid_comp_range"
                writer.writerow(row)
                skip_reason_counts["invalid_comp_range"] = skip_reason_counts.get("invalid_comp_range", 0) + 1
                continue

            comp_range_pips = comp_range / PIP_SIZE
            adr = adr_lookup.get(day)
            comp_pct_adr = (comp_range_pips / adr) if adr else None
            row["comp_range_pips"] = comp_range_pips
            row["comp_pct_adr"] = comp_pct_adr
            if comp_pct_adr is None:
                row["skip_reason"] = "missing_adr"
                writer.writerow(row)
                skip_reason_counts["missing_adr"] = skip_reason_counts.get("missing_adr", 0) + 1
                continue
            comp_pct_adr_quartile = _comp_pct_adr_quartile(comp_pct_adr, q1_cut, q2_cut, q3_cut)
            row["comp_pct_adr_quartile"] = comp_pct_adr_quartile
            if not exp_bars:
                row["skip_reason"] = "missing_exp_bars"
                writer.writerow(row)
                skip_reason_counts["missing_exp_bars"] = skip_reason_counts.get("missing_exp_bars", 0) + 1
                continue

            first_break = None
            first_break_idx = None
            for idx, bar in enumerate(exp_bars):
                up = bar.high > comp_high
                dn = bar.low < comp_low
                if up and dn:
                    first_break = "up"
                    first_break_idx = idx
                    break
                if up:
                    first_break = "up"
                    first_break_idx = idx
                    break
                if dn:
                    first_break = "down"
                    first_break_idx = idx
                    break

            if first_break is None or first_break_idx is None:
                row["skip_reason"] = "no_first_break"
                writer.writerow(row)
                skip_reason_counts["no_first_break"] = skip_reason_counts.get("no_first_break", 0) + 1
                continue

            first_break_bar = exp_bars[first_break_idx]
            first_break_time_min = _minutes_between(_london_dt(day, time(hour=8)), first_break_bar.timestamp.astimezone(LONDON_TZ))
            row["first_break_time_min"] = first_break_time_min
            if first_break_time_min <= 20:
                row["skip_reason"] = "first_break_too_early"
                writer.writerow(row)
                skip_reason_counts["first_break_too_early"] = skip_reason_counts.get("first_break_too_early", 0) + 1
                continue

            impulse_bars = _impulse_window(exp_bars, first_break_idx, max_minutes=120)
            if not impulse_bars:
                row["skip_reason"] = "no_impulse_window"
                writer.writerow(row)
                skip_reason_counts["no_impulse_window"] = skip_reason_counts.get("no_impulse_window", 0) + 1
                continue

            if first_break == "up":
                break_level = comp_high
                impulse_extreme = max(b.high for b in impulse_bars)
                impulse_idx = next(
                    i
                    for i, b in enumerate(exp_bars[first_break_idx:], start=first_break_idx)
                    if b.high == impulse_extreme
                )
                impulse_pips = (impulse_extreme - break_level) / PIP_SIZE
            else:
                break_level = comp_low
                impulse_extreme = min(b.low for b in impulse_bars)
                impulse_idx = next(
                    i
                    for i, b in enumerate(exp_bars[first_break_idx:], start=first_break_idx)
                    if b.low == impulse_extreme
                )
                impulse_pips = (break_level - impulse_extreme) / PIP_SIZE

            if impulse_pips < comp_range_pips:
                row["impulse_pips"] = impulse_pips
                row["skip_reason"] = "impulse_lt_1r"
                writer.writerow(row)
                skip_reason_counts["impulse_lt_1r"] = skip_reason_counts.get("impulse_lt_1r", 0) + 1
                continue

            pullback_level = (
                impulse_extreme - 0.5 * impulse_pips * PIP_SIZE
                if first_break == "up"
                else impulse_extreme + 0.5 * impulse_pips * PIP_SIZE
            )

            pullback_idx = None
            pullback_bar = None
            pullback_swing_extreme = None
            for i in range(impulse_idx + 1, len(exp_bars)):
                bar = exp_bars[i]
                if first_break == "up":
                    if pullback_swing_extreme is None or bar.low < pullback_swing_extreme:
                        pullback_swing_extreme = bar.low
                    if bar.low <= pullback_level:
                        pullback_idx = i
                        pullback_bar = bar
                        break
                else:
                    if pullback_swing_extreme is None or bar.high > pullback_swing_extreme:
                        pullback_swing_extreme = bar.high
                    if bar.high >= pullback_level:
                        pullback_idx = i
                        pullback_bar = bar
                        break

            if pullback_idx is None or pullback_bar is None or pullback_swing_extreme is None:
                row["impulse_pips"] = impulse_pips
                row["skip_reason"] = "no_pullback"
                writer.writerow(row)
                skip_reason_counts["no_pullback"] = skip_reason_counts.get("no_pullback", 0) + 1
                continue

            pullback_time_min = _minutes_between(
                first_break_bar.timestamp.astimezone(LONDON_TZ),
                pullback_bar.timestamp.astimezone(LONDON_TZ),
            )
            row["pullback_time_min"] = pullback_time_min
            if first_break == "up":
                pullback_pips = (impulse_extreme - pullback_swing_extreme) / PIP_SIZE
            else:
                pullback_pips = (pullback_swing_extreme - impulse_extreme) / PIP_SIZE
            pullback_pct = (pullback_pips / impulse_pips) if impulse_pips > 0 else 0.0
            if pullback_pct < 0.5:
                row["impulse_pips"] = impulse_pips
                row["pullback_pct"] = pullback_pct
                row["skip_reason"] = "pullback_lt_50pct"
                writer.writerow(row)
                skip_reason_counts["pullback_lt_50pct"] = skip_reason_counts.get("pullback_lt_50pct", 0) + 1
                continue

            if first_break == "up":
                pivot_level = pullback_bar.high
            else:
                pivot_level = pullback_bar.low

            entry_idx = None
            for i in range(pullback_idx + 1, len(exp_bars)):
                bar = exp_bars[i]
                if first_break == "up":
                    if bar.close > pivot_level:
                        entry_idx = i
                        break
                else:
                    if bar.close < pivot_level:
                        entry_idx = i
                        break

            if entry_idx is None:
                row["impulse_pips"] = impulse_pips
                row["pullback_pct"] = pullback_pct
                row["skip_reason"] = "no_reclaim"
                writer.writerow(row)
                skip_reason_counts["no_reclaim"] = skip_reason_counts.get("no_reclaim", 0) + 1
                continue

            entry_bar = exp_bars[entry_idx]
            entry_reason = "v5_pullback_reclaim"

            if first_break == "up":
                side = "long"
                buffer = 0.1 * comp_range_pips * PIP_SIZE
                stop_price = pullback_swing_extreme - buffer
            else:
                side = "short"
                buffer = 0.1 * comp_range_pips * PIP_SIZE
                stop_price = pullback_swing_extreme + buffer

            dominant = _dominant_side(exp_bars, comp_high, comp_low)
            is_dominant_side = _is_dominant_side(side, dominant)

            row = _compute_trade_path(
                day=day,
                comp_high=comp_high,
                comp_low=comp_low,
                comp_range_pips=comp_range_pips,
                comp_pct_adr=comp_pct_adr,
                comp_pct_adr_quartile=comp_pct_adr_quartile,
                is_dominant_side=is_dominant_side,
                first_break_time_min=first_break_time_min,
                pullback_time_min=pullback_time_min,
                impulse_pips=impulse_pips,
                pullback_pct=pullback_pct,
                entry_reason=entry_reason,
                side=side,
                entry_bar=entry_bar,
                stop_price=stop_price,
                exp_bars=exp_bars,
            )
            if row is None:
                row = _empty_row(fieldnames, day)
                row["comp_range_pips"] = comp_range_pips
                row["comp_pct_adr"] = comp_pct_adr
                row["comp_pct_adr_quartile"] = comp_pct_adr_quartile
                row["first_break_time_min"] = first_break_time_min
                row["pullback_time_min"] = pullback_time_min
                row["impulse_pips"] = impulse_pips
                row["pullback_pct"] = pullback_pct
                row["entry_reason"] = entry_reason
                row["skip_reason"] = "invalid_risk"
                writer.writerow(row)
                skip_reason_counts["invalid_risk"] = skip_reason_counts.get("invalid_risk", 0) + 1
                continue
            row["skip_reason"] = ""
            writer.writerow(row)
            skip_reason_counts["ok"] = skip_reason_counts.get("ok", 0) + 1

    print(f"Saved CE trade paths to: {output_path}")
    print("Skip reason counts")
    for reason in sorted(skip_reason_counts):
        print(f"{reason}: {skip_reason_counts[reason]}")


if __name__ == "__main__":
    main()
