from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars
from src.trading_types import BarRecord

LONDON_TZ = ZoneInfo("Europe/London")
DATASET_PATH = Path("data") / "EURUSD_M5_full.csv"
PATHS_CSV = Path("out") / "ce_paths_full.csv"


@dataclass(frozen=True)
class PathRow:
    day: date
    side: str
    entry_time: datetime
    entry_price: float
    stop_price: float
    risk_pips: float
    mae_r: float
    final_r_at_12: float


@dataclass(frozen=True)
class PolicyResult:
    entry_time: datetime
    result_r: float


def _london_dt(day: date, t: time) -> datetime:
    return datetime.combine(day, t).replace(tzinfo=LONDON_TZ)


def _window_bars(bars: list[BarRecord], start: datetime, end: datetime) -> list[BarRecord]:
    return [b for b in bars if start <= b.timestamp.astimezone(LONDON_TZ) < end]


def _simulate_sl_tp(
    side: str,
    entry: float,
    stop: float,
    tp: float | None,
    bars: Iterable[BarRecord],
) -> float:
    risk = abs(entry - stop)
    for bar in bars:
        high = bar.high
        low = bar.low
        if side == "long":
            sl_hit = low <= stop
            tp_hit = tp is not None and high >= tp
            if sl_hit and tp_hit:
                return -1.0
            if sl_hit:
                return -1.0
            if tp_hit:
                return (tp - entry) / risk
        else:
            sl_hit = high >= stop
            tp_hit = tp is not None and low <= tp
            if sl_hit and tp_hit:
                return -1.0
            if sl_hit:
                return -1.0
            if tp_hit:
                return (entry - tp) / risk
    last = None
    for last in bars:
        pass
    if last is None:
        return 0.0
    pnl = last.close - entry if side == "long" else entry - last.close
    return pnl / risk if risk > 0 else 0.0


def _simulate_policy_a(side: str, entry: float, stop: float, bars: list[BarRecord]) -> float:
    risk = abs(entry - stop)
    if risk <= 0:
        return 0.0
    realized = 0.0
    half = 0.5
    hit_1r = False
    for bar in bars:
        high = bar.high
        low = bar.low
        if not hit_1r:
            if side == "long":
                sl_hit = low <= stop
                one_hit = high >= entry + risk
            else:
                sl_hit = high >= stop
                one_hit = low <= entry - risk
            if sl_hit and one_hit:
                return -1.0
            if sl_hit:
                return -1.0
            if one_hit:
                realized += half * 1.0
                hit_1r = True
                stop = entry
        if hit_1r:
            if side == "long":
                sl_hit = low <= stop
                tp_hit = high >= entry + 2 * risk
            else:
                sl_hit = high >= stop
                tp_hit = low <= entry - 2 * risk
            if sl_hit and tp_hit:
                return realized
            if sl_hit:
                return realized
            if tp_hit:
                return realized + half * 2.0
    last = bars[-1] if bars else None
    if last is None:
        return realized
    if hit_1r:
        pnl = last.close - entry if side == "long" else entry - last.close
        return realized + half * (pnl / risk)
    pnl = last.close - entry if side == "long" else entry - last.close
    return pnl / risk


def _simulate_policy_b(side: str, entry: float, stop: float, bars: list[BarRecord]) -> float:
    return _simulate_sl_tp(side, entry, stop, None, bars)


def _simulate_policy_c(side: str, entry: float, stop: float, bars: list[BarRecord]) -> float:
    risk = abs(entry - stop)
    if risk <= 0:
        return 0.0
    hit_1r = False
    for bar in bars:
        high = bar.high
        low = bar.low
        if not hit_1r:
            if side == "long":
                sl_hit = low <= stop
                one_hit = high >= entry + risk
            else:
                sl_hit = high >= stop
                one_hit = low <= entry - risk
            if sl_hit and one_hit:
                return -1.0
            if sl_hit:
                return -1.0
            if one_hit:
                hit_1r = True
                stop = entry - 0.25 * risk if side == "long" else entry + 0.25 * risk
        if hit_1r:
            if side == "long":
                sl_hit = low <= stop
                tp_hit = high >= entry + 2 * risk
            else:
                sl_hit = high >= stop
                tp_hit = low <= entry - 2 * risk
            if sl_hit and tp_hit:
                return -0.25
            if sl_hit:
                return -0.25
            if tp_hit:
                return 2.0
    last = bars[-1] if bars else None
    if last is None:
        return 0.0
    pnl = last.close - entry if side == "long" else entry - last.close
    return pnl / risk


def _simulate_policy_d(side: str, entry: float, stop: float, bars: list[BarRecord], tp_mult: float) -> float:
    risk = abs(entry - stop)
    tp = entry + tp_mult * risk if side == "long" else entry - tp_mult * risk
    return _simulate_sl_tp(side, entry, stop, tp, bars)

def _simulate_policy_e(
    side: str,
    entry: float,
    stop: float,
    bars: list[BarRecord],
    exit_minutes: int = 120,
) -> float:
    # Exit at entry_time + exit_minutes (or earlier if bars end)
    if not bars:
        return 0.0
    start = bars[0].timestamp
    cutoff = start + timedelta(minutes=exit_minutes)
    bars_until_cutoff = [b for b in bars if b.timestamp <= cutoff]
    if not bars_until_cutoff:
        # if cutoff is before first bar timestamp (edge case), just use first bar
        bars_until_cutoff = [bars[0]]

    # SL only, no TP, time exit at last bar in this truncated window
    return _simulate_sl_tp(side, entry, stop, None, bars_until_cutoff)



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


def _max_drawdown(results: list[PolicyResult]) -> float:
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


def _monthly_stats(results: list[PolicyResult]) -> list[tuple[str, dict[str, float | int | None]]]:
    buckets: dict[str, list[PolicyResult]] = {}
    for tr in results:
        month = tr.entry_time.astimezone(LONDON_TZ).strftime("%Y-%m")
        buckets.setdefault(month, []).append(tr)
    rows: list[tuple[str, dict[str, float | int | None]]] = []
    for month in sorted(buckets):
        trades = buckets[month]
        rs = [t.result_r for t in trades]
        rows.append(
            (
                month,
                {
                    "trades": len(trades),
                    "winrate": _winrate(rs),
                    "avg_r": _avg_r(rs),
                    "pf": _profit_factor(rs),
                    "max_dd": _max_drawdown(trades),
                },
            )
        )
    return rows


def _print_policy_summary(name: str, results: list[PolicyResult]) -> None:
    rs = [r.result_r for r in results]
    pf = _profit_factor(rs)
    print(name)
    print(f"Trades: {len(results)}")
    print(f"Winrate: {_winrate(rs):.2f}%")
    print(f"Avg R: {_avg_r(rs):.4f}")
    print(f"Profit Factor: {pf:.3f}" if pf is not None else "Profit Factor: n/a")
    print(f"Max DD (R): {_max_drawdown(results):.2f}")
    print("Monthly stats")
    print("month | trades | winrate | avg_r | pf | max_dd")
    print("-" * 62)
    for month, stats in _monthly_stats(results):
        pf_str = "n/a" if stats["pf"] is None else f"{stats['pf']:.3f}"
        print(
            f"{month} | {stats['trades']} | {stats['winrate']:.2f}% | "
            f"{stats['avg_r']:.4f} | {pf_str} | {stats['max_dd']:.2f}"
        )
    print()


def _parse_row(row: dict[str, str]) -> PathRow | None:
    try:
        day = date.fromisoformat(row["date"])
        entry_time = datetime.fromisoformat(row["entry_time"])
        return PathRow(
            day=day,
            side=row["side"],
            entry_time=entry_time,
            entry_price=float(row["entry_price"]),
            stop_price=float(row["stop_price"]),
            risk_pips=float(row["risk_pips"]),
            mae_r=float(row["mae_r"]),
            final_r_at_12=float(row["final_r_at_12"]),
        )
    except Exception:
        return None


def _compute_hit_times(
    side: str,
    entry: float,
    stop: float,
    bars: list[BarRecord],
) -> dict[str, int | None]:
    risk = abs(entry - stop)
    hits = {"1r": None, "2r": None, "neg1r": None}
    for bar in bars:
        elapsed = int((bar.timestamp - bars[0].timestamp).total_seconds() // 60)
        if side == "long":
            if hits["1r"] is None and bar.high >= entry + risk:
                hits["1r"] = elapsed
            if hits["2r"] is None and bar.high >= entry + 2 * risk:
                hits["2r"] = elapsed
            if hits["neg1r"] is None and bar.low <= entry - risk:
                hits["neg1r"] = elapsed
        else:
            if hits["1r"] is None and bar.low <= entry - risk:
                hits["1r"] = elapsed
            if hits["2r"] is None and bar.low <= entry - 2 * risk:
                hits["2r"] = elapsed
            if hits["neg1r"] is None and bar.high >= entry + risk:
                hits["neg1r"] = elapsed
    return hits


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes", "y", "t"}


def _compute_first_hit_flags(df: pd.DataFrame) -> pd.DataFrame:
    df["time_to_1r_min"] = pd.to_numeric(df.get("time_to_1r_min"), errors="coerce")
    df["time_to_neg1r_min"] = pd.to_numeric(df.get("time_to_neg1r_min"), errors="coerce")
    plus_time = df["time_to_1r_min"]
    neg_time = df["time_to_neg1r_min"]

    df["ambiguous_1r"] = plus_time.notna() & neg_time.notna() & (plus_time == neg_time)
    df["hit_plus_first"] = plus_time.notna() & (neg_time.isna() | (plus_time < neg_time))
    df["hit_minus_first"] = neg_time.notna() & (plus_time.isna() | (neg_time < plus_time))
    return df


def _print_q1_stats(df: pd.DataFrame) -> None:
    df["mfe_r"] = pd.to_numeric(df["mfe_r"], errors="coerce")
    df["mae_r"] = pd.to_numeric(df["mae_r"], errors="coerce")
    df["time_to_mfe_min"] = pd.to_numeric(df["time_to_mfe_min"], errors="coerce")
    df["time_to_mae_min"] = pd.to_numeric(df["time_to_mae_min"], errors="coerce")
    df["hit_1r"] = df["hit_1r"].astype(str).str.lower().isin({"true", "1", "yes", "y", "t"})
    df["hit_neg1r"] = df["hit_neg1r"].astype(str).str.lower().isin({"true", "1", "yes", "y", "t"})
    df = _compute_first_hit_flags(df)

    df_q1 = df[df["comp_pct_adr_quartile"] == "Q1"]
    total = len(df_q1)
    ambiguous = int(df_q1["ambiguous_1r"].sum())
    denom = total - ambiguous
    count_hit_plus = int(df_q1["hit_plus_first"].sum())
    prob = (count_hit_plus / denom) if denom else 0.0

    hit_1r = df_q1["hit_1r"]
    hit_neg1r = df_q1["hit_neg1r"]
    count_hit_1r = int(hit_1r.sum())
    count_hit_neg1r = int(hit_neg1r.sum())
    count_both = int((hit_1r & hit_neg1r).sum())
    count_neither = int((~hit_1r & ~hit_neg1r).sum())

    print("Conditional stats — Q1 only")
    print(f"Trades: {total}")
    print(f"P(hit +1R before -1R): {prob:.2%}")
    print("Q1 sanity counts")
    print(f"count_hit_1r: {count_hit_1r}")
    print(f"count_hit_neg1r: {count_hit_neg1r}")
    print(f"count_both: {count_both}")
    print(f"count_neither: {count_neither}")
    print(f"count_ambiguous: {ambiguous}")
    print()


def _print_diagnostic_groups(df: pd.DataFrame) -> None:
    df["first_break_time_min"] = pd.to_numeric(df["first_break_time_min"], errors="coerce")
    df["hit_1r"] = df["hit_1r"].astype(str).str.lower().isin({"true", "1", "yes", "y", "t"})
    df["hit_neg1r"] = df["hit_neg1r"].astype(str).str.lower().isin({"true", "1", "yes", "y", "t"})
    df = _compute_first_hit_flags(df)

    def _print_group_stats(group_name: str, subset: pd.DataFrame) -> None:
        trades = len(subset)
        ambiguous = int(subset["ambiguous_1r"].sum())
        denom = trades - ambiguous
        if denom:
            prob = (subset["hit_plus_first"].sum() / denom) * 100.0
        else:
            prob = 0.0
        count_hit_1r = int(subset["hit_1r"].sum())
        count_hit_neg1r = int(subset["hit_neg1r"].sum())
        count_both = int((subset["hit_1r"] & subset["hit_neg1r"]).sum())
        print(
            f"{group_name} | {trades} | {prob:.2f}% | "
            f"{count_hit_1r} | {count_hit_neg1r} | {count_both}"
        )

    print("Diagnostics — P(hit +1R before -1R) by comp_pct_adr_quartile")
    print("group | trades | P(+1R before -1R) | count_hit_1r | count_hit_neg1r | count_both")
    for quartile in ["Q1", "Q2", "Q3", "Q4"]:
        subset = df[df["comp_pct_adr_quartile"] == quartile]
        _print_group_stats(quartile, subset)
    print()

    df["first_break_bucket"] = pd.cut(
        df["first_break_time_min"],
        bins=[-float("inf"), 10, 20, float("inf")],
        labels=["<=10", "10-20", ">20"],
        include_lowest=True,
    )
    print("Diagnostics — P(hit +1R before -1R) by first_break_time_min bucket")
    print("group | trades | P(+1R before -1R) | count_hit_1r | count_hit_neg1r | count_both")
    for bucket in ["<=10", "10-20", ">20"]:
        subset = df[df["first_break_bucket"] == bucket]
        _print_group_stats(bucket, subset)
    print()


def _print_raw_diagnostics(df: pd.DataFrame) -> None:
    df["hit_2r"] = df["hit_2r"].astype(str).str.lower().isin({"true", "1", "yes", "y", "t"})
    df["hit_1r"] = df["hit_1r"].astype(str).str.lower().isin({"true", "1", "yes", "y", "t"})
    df["hit_neg1r"] = df["hit_neg1r"].astype(str).str.lower().isin({"true", "1", "yes", "y", "t"})
    df = _compute_first_hit_flags(df)

    total = len(df)
    ambiguous = int(df["ambiguous_1r"].sum())
    denom = total - ambiguous
    count_hit_plus = int(df["hit_plus_first"].sum())
    prob_hit_plus = (count_hit_plus / denom) * 100.0 if denom else 0.0

    count_hit_2r_after = int((df["hit_plus_first"] & df["hit_2r"]).sum())
    prob_hit_2r_given = (count_hit_2r_after / count_hit_plus) * 100.0 if count_hit_plus else 0.0

    print("RAW diagnostics (no filters)")
    print(f"Trades: {total}")
    print(f"P(hit +1R before -1R): {prob_hit_plus:.2f}%")
    print(f"P(hit +2R | hit +1R before -1R): {prob_hit_2r_given:.2f}%")
    print()


def main() -> None:
    if not PATHS_CSV.exists():
        raise FileNotFoundError(f"Missing file: {PATHS_CSV}")
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset not found: {DATASET_PATH}")

    rows: list[PathRow] = []
    raw_rows: list[dict[str, str]] = []
    with PATHS_CSV.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_rows.append(row)
            parsed = _parse_row(row)
            if parsed:
                rows.append(parsed)

    df = pd.read_csv(PATHS_CSV)
    df["comp_pct_adr"] = pd.to_numeric(df["comp_pct_adr"], errors="coerce")
    df["comp_pct_adr_quartile"] = pd.qcut(df["comp_pct_adr"], 4, labels=["Q1", "Q2", "Q3", "Q4"])
    _print_raw_diagnostics(df)
    _print_q1_stats(df)
    _print_diagnostic_groups(df)

    bars = load_bars(DATASET_PATH)
    grouped = group_bars_by_london_date(bars)

    policy_a: list[PolicyResult] = []
    policy_b: list[PolicyResult] = []
    policy_c: list[PolicyResult] = []
    policy_d: dict[float, list[PolicyResult]] = {tp: [] for tp in [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5]}
    policy_e: list[PolicyResult] = []


    hit_1r_before_neg1r = 0
    hit_1r_count = 0
    hit_2r_after_1r = 0
    winners_mae: list[float] = []
    losers_mae: list[float] = []

    for row in rows:
        day_bars = grouped.get(row.day)
        if not day_bars:
            continue
        end_dt = _london_dt(row.day, time(hour=12))
        entry_dt = row.entry_time.astimezone(LONDON_TZ)
        bars_after_entry = _window_bars(day_bars, entry_dt, end_dt)
        if not bars_after_entry:
            continue

        result_a = _simulate_policy_a(row.side, row.entry_price, row.stop_price, bars_after_entry)
        result_b = _simulate_policy_b(row.side, row.entry_price, row.stop_price, bars_after_entry)
        result_c = _simulate_policy_c(row.side, row.entry_price, row.stop_price, bars_after_entry)
        result_e = _simulate_policy_e(row.side, row.entry_price, row.stop_price, bars_after_entry, exit_minutes=120)
        policy_a.append(PolicyResult(entry_time=row.entry_time, result_r=result_a))
        policy_b.append(PolicyResult(entry_time=row.entry_time, result_r=result_b))
        policy_c.append(PolicyResult(entry_time=row.entry_time, result_r=result_c))
        policy_e.append(PolicyResult(entry_time=row.entry_time, result_r=result_e))
        for tp in policy_d:
            res = _simulate_policy_d(row.side, row.entry_price, row.stop_price, bars_after_entry, tp)
            policy_d[tp].append(PolicyResult(entry_time=row.entry_time, result_r=res))

        hits = _compute_hit_times(row.side, row.entry_price, row.stop_price, bars_after_entry)
        if hits["1r"] is not None:
            hit_1r_count += 1
            if hits["neg1r"] is None or hits["1r"] < hits["neg1r"]:
                hit_1r_before_neg1r += 1
                if hits["2r"] is not None and hits["2r"] >= hits["1r"]:
                    hit_2r_after_1r += 1

        if row.final_r_at_12 > 0:
            winners_mae.append(row.mae_r)
        elif row.final_r_at_12 < 0:
            losers_mae.append(row.mae_r)

    p_hit_1r_before = (hit_1r_before_neg1r / hit_1r_count) * 100.0 if hit_1r_count else 0.0
    p_hit_2r_given_1r = (hit_2r_after_1r / hit_1r_before_neg1r) * 100.0 if hit_1r_before_neg1r else 0.0

    winners_mae_sorted = sorted(winners_mae)
    losers_mae_sorted = sorted(losers_mae)
    median_winners = winners_mae_sorted[len(winners_mae_sorted) // 2] if winners_mae_sorted else 0.0
    median_losers = losers_mae_sorted[len(losers_mae_sorted) // 2] if losers_mae_sorted else 0.0

    print("Key path diagnostics")
    print(f"P(hit +1R before -1R): {p_hit_1r_before:.2f}%")
    print(f"P(hit +2R | hit +1R first): {p_hit_2r_given_1r:.2f}%")
    print(f"median(mae_r) winners: {median_winners:.2f}")
    print(f"median(mae_r) losers: {median_losers:.2f}")
    print()

    _print_policy_summary("Policy A: 50% at +1R, SL->BE, rest TP 2R", policy_a)
    _print_policy_summary("Policy B: SL -1R only, time exit", policy_b)
    _print_policy_summary("Policy C: TP 2R, SL -> -0.25R after +1R", policy_c)
    _print_policy_summary("Policy E: SL -1R only, exit after 120 minutes", policy_e)

    for tp, results in policy_d.items():
        _print_policy_summary(f"Policy D: TP {tp:.2f}R, SL -1R", results)


if __name__ == "__main__":
    main()
