from __future__ import annotations

import csv
from pathlib import Path


DATA_PATH = Path("out") / "ce_analytics_full.csv"


def _to_float(value: str) -> float | None:
    if value is None:
        return None
    s = value.strip()
    if s == "":
        return None
    return float(s)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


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


def _quartile_bins(values: list[float]) -> list[float]:
    return [
        _percentile(values, 0.25) or 0.0,
        _percentile(values, 0.50) or 0.0,
        _percentile(values, 0.75) or 0.0,
    ]


def _assign_quartile(value: float, cuts: list[float]) -> int:
    if value <= cuts[0]:
        return 1
    if value <= cuts[1]:
        return 2
    if value <= cuts[2]:
        return 3
    return 4


def _format_num(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return ""
    return f"{value:.{decimals}f}"


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing file: {DATA_PATH}")

    rows: list[dict[str, float]] = []
    comp_pct_values: list[float] = []

    with DATA_PATH.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            comp_pct = _to_float(row.get("comp_pct_adr", ""))
            exp_ratio = _to_float(row.get("exp_ratio", ""))
            if comp_pct is None or exp_ratio is None:
                continue
            rows.append({"comp_pct_adr": comp_pct, "exp_ratio": exp_ratio})
            comp_pct_values.append(comp_pct)

    if not rows:
        print("No rows with comp_pct_adr and exp_ratio.")
        return

    cuts = _quartile_bins(comp_pct_values)
    buckets: dict[int, list[float]] = {1: [], 2: [], 3: [], 4: []}
    for row in rows:
        q = _assign_quartile(row["comp_pct_adr"], cuts)
        buckets[q].append(row["exp_ratio"])

    print("Contraction/Expansion summary by comp_pct_adr quartile")
    print("quartile | count | exp_ratio_p25 | exp_ratio_med | exp_ratio_p75 | %>=2 | %>=3 | %>=4")
    print("-" * 92)
    for q in (1, 2, 3, 4):
        ratios = buckets[q]
        count = len(ratios)
        pct2 = (sum(1 for r in ratios if r >= 2.0) / count * 100.0) if count else 0.0
        pct3 = (sum(1 for r in ratios if r >= 3.0) / count * 100.0) if count else 0.0
        pct4 = (sum(1 for r in ratios if r >= 4.0) / count * 100.0) if count else 0.0
        print(
            f"Q{q} | {count} | {_format_num(_percentile(ratios, 0.25), 2)} | "
            f"{_format_num(_median(ratios), 2)} | {_format_num(_percentile(ratios, 0.75), 2)} | "
            f"{_format_num(pct2, 1)} | {_format_num(pct3, 1)} | {_format_num(pct4, 1)}"
        )


if __name__ == "__main__":
    main()
