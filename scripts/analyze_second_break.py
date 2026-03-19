from __future__ import annotations

import csv
from pathlib import Path


DATA_PATH = Path("out") / "or_analytics_full.csv"


def _to_float(value: str) -> float | None:
    if value is None:
        return None
    s = value.strip()
    if s == "":
        return None
    return float(s)


def _to_bool(value: str) -> bool:
    return value.strip().lower() == "true"


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing file: {DATA_PATH}")

    total = 0
    second_wins = 0
    first_wins = 0
    ratio_diffs: list[float] = []

    with DATA_PATH.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("or_minutes") != "15":
                continue
            if not _to_bool(row.get("both_sides_broke", "false")):
                continue

            first_break = row.get("first_break_side")
            if first_break not in ("up", "down"):
                continue

            mfe_up = _to_float(row.get("mfe_up_pips", ""))
            mfe_dn = _to_float(row.get("mfe_dn_pips", ""))
            or_pips = _to_float(row.get("or_pips", ""))
            if mfe_up is None or mfe_dn is None or or_pips is None or or_pips <= 0:
                continue

            total += 1
            if mfe_up == mfe_dn:
                continue

            larger_side = "up" if mfe_up > mfe_dn else "down"
            second_break_side = "down" if first_break == "up" else "up"

            if larger_side == second_break_side:
                second_wins += 1
            else:
                first_wins += 1

            ratio_diff = abs(mfe_up - mfe_dn) / or_pips
            ratio_diffs.append(ratio_diff)

    pct_second = (second_wins / total) * 100.0 if total else 0.0
    pct_first = (first_wins / total) * 100.0 if total else 0.0
    avg_ratio_diff = sum(ratio_diffs) / len(ratio_diffs) if ratio_diffs else 0.0

    print("Second-break analysis (OR15, both sides broke)")
    print(f"Days: {total}")
    print(f"% second break side dominates: {pct_second:.2f}%")
    print(f"% first break side dominates: {pct_first:.2f}%")
    print(f"Average ratio difference (|MFE_up - MFE_dn| / OR): {avg_ratio_diff:.3f}")


if __name__ == "__main__":
    main()
