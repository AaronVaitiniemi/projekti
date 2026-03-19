"""Sanity check for CE paths full export columns."""

from __future__ import annotations

import csv
from pathlib import Path


REQUIRED_COLUMNS = {
    "date",
    "comp_pct_adr",
    "comp_pct_adr_quartile",
    "skip_reason",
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

    print("Sanity checks passed for CE paths full export columns.")


if __name__ == "__main__":
    main()
