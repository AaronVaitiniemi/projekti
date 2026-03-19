"""Sanity check for CE structured v5 export columns."""

from __future__ import annotations

import csv
from pathlib import Path


REQUIRED_COLUMNS = {
    "impulse_pips",
    "pullback_pct",
    "entry_reason",
}


def main() -> None:
    data_path = Path("out") / "ce_paths_full.csv"
    if not data_path.exists():
        raise FileNotFoundError(f"Missing file: {data_path}")

    with data_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise SystemExit("Sanity check failed: CSV missing header.")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise SystemExit(f"Sanity check failed: missing columns {sorted(missing)}")

    print("Sanity checks passed for CE structured v5 export columns.")


if __name__ == "__main__":
    main()
