from __future__ import annotations

import csv
import sys
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars
from src.trading_types import BarRecord


DATA_PATH = Path("out") / "ce_analytics_full.csv"
DATASET_PATH = Path("data") / "EURUSD_M5_full.csv"
LONDON_TZ = ZoneInfo("Europe/London")


def _to_float(value: str) -> float | None:
    if value is None:
        return None
    s = value.strip()
    if s == "":
        return None
    return float(s)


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


def _window_bars(bars: list[BarRecord], day, start: time, end: time) -> list[BarRecord]:
    start_dt = datetime.combine(day, start).replace(tzinfo=LONDON_TZ)
    end_dt = datetime.combine(day, end).replace(tzinfo=LONDON_TZ)
    return [b for b in bars if start_dt <= b.timestamp.astimezone(LONDON_TZ) < end_dt]


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing file: {DATA_PATH}")
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset not found: {DATASET_PATH}")

    rows: dict[str, dict[str, float]] = {}
    comp_pct_values: list[float] = []

    with DATA_PATH.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            comp_pct = _to_float(row.get("comp_pct_adr", ""))
            exp_up = _to_float(row.get("exp_mfe_up_pips", ""))
            exp_dn = _to_float(row.get("exp_mfe_dn_pips", ""))
            comp_range = _to_float(row.get("comp_range_pips", ""))
            first_break = row.get("first_break_side")
            if comp_pct is None or exp_up is None or exp_dn is None or comp_range is None:
                continue
            date_key = row.get("date")
            if not date_key:
                continue
            rows[date_key] = {
                "comp_pct_adr": comp_pct,
                "exp_up": exp_up,
                "exp_dn": exp_dn,
                "comp_range": comp_range,
            }
            comp_pct_values.append(comp_pct)

    q1_cut = _percentile(comp_pct_values, 0.25)
    if q1_cut is None:
        print("Unable to compute Q1.")
        return

    bars = load_bars(DATASET_PATH)
    grouped = group_bars_by_london_date(bars)

    total = 0
    same = 0
    opposite = 0

    for day, day_bars in grouped.items():
        day_key = day.isoformat()
        row = rows.get(day_key)
        if row is None:
            continue
        if row["comp_pct_adr"] > q1_cut:
            continue

        comp_bars = _window_bars(day_bars, day, time(hour=6), time(hour=8))
        exp_bars = _window_bars(day_bars, day, time(hour=8), time(hour=12))
        if not comp_bars or not exp_bars:
            continue

        comp_high = max(b.high for b in comp_bars)
        comp_low = min(b.low for b in comp_bars)

        first_break = None
        for bar in exp_bars:
            up = bar.high > comp_high
            dn = bar.low < comp_low
            if up and dn:
                first_break = "up"
                break
            if up:
                first_break = "up"
                break
            if dn:
                first_break = "down"
                break

        if first_break not in ("up", "down"):
            continue

        comp_range = row["comp_range"]
        exp_up = row["exp_up"]
        exp_dn = row["exp_dn"]
        dominant = "up" if exp_up >= exp_dn else "down"
        if dominant == "up":
            if exp_up < 2.0 * comp_range:
                continue
        else:
            if exp_dn < 2.0 * comp_range:
                continue

        total += 1
        if dominant == first_break:
            same += 1
        else:
            opposite += 1

    pct_same = (same / total) * 100.0 if total else 0.0
    pct_opp = (opposite / total) * 100.0 if total else 0.0

    print("CE first-break alignment (Q1, dominant side reaches 2R)")
    print(f"Rows: {total}")
    print(f"% dominant same as first break: {pct_same:.2f}%")
    print(f"% dominant opposite first break: {pct_opp:.2f}%")


if __name__ == "__main__":
    main()
