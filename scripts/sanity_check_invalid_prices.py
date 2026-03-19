from __future__ import annotations

import csv
from pathlib import Path

PRICE_COLS = [
    "bid_open",
    "bid_high",
    "bid_low",
    "bid_close",
    "ask_open",
    "ask_high",
    "ask_low",
    "ask_close",
    "mid_open",
    "mid_high",
    "mid_low",
    "mid_close",
]


def count_invalid_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return 0
        if not set(PRICE_COLS).issubset(reader.fieldnames):
            return 0

        invalid = 0
        for row in reader:
            try:
                if any(float(row[c]) <= 0 for c in PRICE_COLS):
                    invalid += 1
            except Exception:
                invalid += 1
        return invalid


if __name__ == "__main__":
    data_file = Path("data") / "EURUSD_M5_full.csv"
    print("Checking:", data_file)
    if not data_file.exists():
        raise SystemExit(f"Missing {data_file}")
    invalid = count_invalid_rows(data_file)
    print(f"Invalid price rows (<=0): {invalid}")
