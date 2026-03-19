"""Sanity check for opening range analytics."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars
from src.opening_range_analytics import compute_opening_range_features


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    bars = load_bars(data_file)
    grouped = group_bars_by_london_date(bars)
    days = sorted(grouped.items(), key=lambda item: item[0])
    if not days:
        print("No bars loaded.")
        return
    sample_day = days[min(25, len(days) - 1)][0]
    features = compute_opening_range_features(days, sample_day, or_minutes=15)
    print(f"Sample day: {sample_day.isoformat()}")
    print(features)


if __name__ == "__main__":
    main()
