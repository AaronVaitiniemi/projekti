"""Sanity check for CE paths Q1 dominant-side stats."""

from __future__ import annotations

import csv
from pathlib import Path


REQUIRED_COLUMNS = {
    "comp_pct_adr_quartile",
    "is_dominant_side",
    "hit_plus_1r_first",
    "hit_minus_1r_first",
}


def _is_bool_str(value: str) -> bool:
    return value.strip().lower() in {"true", "false", "1", "0", "yes", "no"}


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
        for idx, row in enumerate(reader, start=2):
            for key in ("is_dominant_side", "hit_plus_1r_first", "hit_minus_1r_first"):
                if key not in row:
                    continue
                if row[key] == "":
                    raise SystemExit(f"Sanity check failed: empty {key} at line {idx}.")
                if not _is_bool_str(row[key]):
                    raise SystemExit(f"Sanity check failed: {key} not bool-ish at line {idx}.")
            break

    print("Sanity checks passed for CE paths Q1 dominant-side columns.")


if __name__ == "__main__":
    main()
