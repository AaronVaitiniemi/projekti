from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars
from src.opening_range_analytics import compute_opening_range_features


DATASET_PATHS = {
    "dev": Path("data") / "EURUSD_M5_dev.csv",
    "full": Path("data") / "EURUSD_M5_full.csv",
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run opening range analytics")
    parser.add_argument("--dataset", choices=["dev", "full"], default="dev")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    dataset_path = DATASET_PATHS[args.dataset]
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")

    bars = load_bars(dataset_path)
    grouped = group_bars_by_london_date(bars)
    days = sorted(grouped.items(), key=lambda item: item[0])

    output_path = Path("out") / f"or_analytics_{args.dataset}.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "date",
        "or_minutes",
        "or_high",
        "or_low",
        "or_pips",
        "or_pct_adr",
        "mfe_up_pips",
        "mfe_dn_pips",
        "time_to_break_min",
        "both_sides_broke",
        "first_break_side",
        "max_close_outside_pips",
        "adr_20_pips",
    ]

    rows_with_adr = 0
    first_with_adr: dict[str, object] | None = None

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for day, _bars in days:
            for or_minutes in (15, 30):
                row = compute_opening_range_features(days, day, or_minutes=or_minutes)
                if row is None:
                    continue
                if row.get("adr_20_pips") is not None:
                    rows_with_adr += 1
                    if first_with_adr is None:
                        first_with_adr = row
                writer.writerow(row)

    print(f"Saved opening range analytics to: {output_path}")
    print(f"Rows with ADR filled: {rows_with_adr}")
    if first_with_adr is not None:
        print("First ADR row:", first_with_adr)


if __name__ == "__main__":
    main()
