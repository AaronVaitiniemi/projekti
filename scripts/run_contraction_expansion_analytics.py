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
from src.opening_range_analytics import compute_daily_adr_pips

LONDON_TZ = ZoneInfo("Europe/London")


def _london_dt(day, t: time) -> datetime:
    return datetime.combine(day, t).replace(tzinfo=LONDON_TZ)


def _window_bars(bars, day, start: time, end: time):
    start_dt = _london_dt(day, start)
    end_dt = _london_dt(day, end)
    return [b for b in bars if start_dt <= b.timestamp.astimezone(LONDON_TZ) < end_dt]


def main() -> None:
    dataset_path = Path("data") / "EURUSD_M5_full.csv"
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")

    bars = load_bars(dataset_path)
    grouped = group_bars_by_london_date(bars)
    days = sorted(grouped.items(), key=lambda item: item[0])

    adr_lookup = compute_daily_adr_pips(days)

    output_path = Path("out") / "ce_analytics_full.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "date",
        "comp_high",
        "comp_low",
        "comp_range_pips",
        "adr_20_pips",
        "comp_pct_adr",
        "exp_mfe_up_pips",
        "exp_mfe_dn_pips",
        "exp_ratio",
    ]

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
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

            exp_high = max(b.high for b in exp_bars)
            exp_low = min(b.low for b in exp_bars)
            exp_mfe_up = (exp_high - comp_high) / 0.0001
            exp_mfe_dn = (comp_low - exp_low) / 0.0001
            comp_range_pips = comp_range / 0.0001
            exp_ratio = max(exp_mfe_up, exp_mfe_dn) / comp_range_pips

            adr = adr_lookup.get(day)
            comp_pct_adr = (comp_range_pips / adr) if adr else None

            writer.writerow(
                {
                    "date": day.isoformat(),
                    "comp_high": comp_high,
                    "comp_low": comp_low,
                    "comp_range_pips": comp_range_pips,
                    "adr_20_pips": adr,
                    "comp_pct_adr": comp_pct_adr,
                    "exp_mfe_up_pips": exp_mfe_up,
                    "exp_mfe_dn_pips": exp_mfe_dn,
                    "exp_ratio": exp_ratio,
                }
            )

    print(f"Saved contraction/expansion analytics to: {output_path}")


if __name__ == "__main__":
    main()
