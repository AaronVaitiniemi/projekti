from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


DATA_PATH = Path("out") / "or_analytics_full.csv"


@dataclass(frozen=True)
class Row:
    or_minutes: int
    first_break_side: str | None
    both_sides_broke: bool
    mfe_up_pips: float
    mfe_dn_pips: float
    or_pips: float
    or_pct_adr: float | None

    @property
    def max_mfe(self) -> float:
        return max(self.mfe_up_pips, self.mfe_dn_pips)

    @property
    def one_r_expansion(self) -> bool:
        return self.or_pips > 0 and self.max_mfe >= self.or_pips

    @property
    def expansion_ratio(self) -> float | None:
        if self.or_pips <= 0:
            return None
        return self.max_mfe / self.or_pips


def _to_float(value: str) -> float | None:
    if value is None:
        return None
    s = value.strip()
    if s == "":
        return None
    return float(s)


def _to_bool(value: str) -> bool:
    return value.strip().lower() == "true"


def _percent(value: float, total: int) -> float:
    if total == 0:
        return 0.0
    return (value / total) * 100.0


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


def _format_num(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return ""
    return f"{value:.{decimals}f}"


def load_rows(path: Path) -> list[Row]:
    rows: list[Row] = []
    with path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            or_minutes = int(raw["or_minutes"])
            first_break = raw.get("first_break_side") or None
            both_sides = _to_bool(raw["both_sides_broke"])
            mfe_up = _to_float(raw["mfe_up_pips"])
            mfe_dn = _to_float(raw["mfe_dn_pips"])
            or_pips = _to_float(raw.get("or_pips", ""))
            or_pct_adr = _to_float(raw.get("or_pct_adr", ""))
            if mfe_up is None or mfe_dn is None or or_pips is None:
                continue
            rows.append(
                Row(
                    or_minutes=or_minutes,
                    first_break_side=first_break,
                    both_sides_broke=both_sides,
                    mfe_up_pips=mfe_up,
                    mfe_dn_pips=mfe_dn,
                    or_pips=or_pips,
                    or_pct_adr=or_pct_adr,
                )
            )
    return rows


def summarize(rows: Iterable[Row]) -> dict[str, float | int | None]:
    items = list(rows)
    count = len(items)
    first_break_count = sum(1 for r in items if r.first_break_side is not None)
    both_sides_count = sum(1 for r in items if r.both_sides_broke)
    one_r_count = sum(1 for r in items if r.one_r_expansion)
    ratios = [r.expansion_ratio for r in items if r.expansion_ratio is not None]
    ratios = [r for r in ratios if r is not None]
    return {
        "count": count,
        "pct_first_break": _percent(first_break_count, count),
        "pct_both_sides": _percent(both_sides_count, count),
        "pct_one_r": _percent(one_r_count, count),
        "ratio_p25": _percentile(ratios, 0.25),
        "ratio_med": _median(ratios),
        "ratio_p75": _percentile(ratios, 0.75),
    }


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


def _print_table(title: str, rows: list[tuple[str, dict[str, float | int | None]]]) -> None:
    headers = [
        "group",
        "count",
        "% first_break",
        "% both_sides",
        "% oneR_exp",
        "ratio_p25",
        "ratio_med",
        "ratio_p75",
    ]
    print(title)
    print(" | ".join(headers))
    print("-" * 86)
    for label, stats in rows:
        line = [
            label,
            str(stats["count"]),
            _format_num(stats["pct_first_break"], 1),
            _format_num(stats["pct_both_sides"], 1),
            _format_num(stats["pct_one_r"], 1),
            _format_num(stats["ratio_p25"], 2),
            _format_num(stats["ratio_med"], 2),
            _format_num(stats["ratio_p75"], 2),
        ]
        print(" | ".join(line))
    print()


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing file: {DATA_PATH}")
    rows = load_rows(DATA_PATH)

    grouped = {15: [], 30: []}
    for row in rows:
        if row.or_minutes in grouped:
            grouped[row.or_minutes].append(row)

    top_rows: list[tuple[str, dict[str, float | int | None]]] = []
    for minutes in (15, 30):
        top_rows.append((f"OR{minutes}", summarize(grouped[minutes])))

    _print_table("Summary by OR minutes", top_rows)

    or_pct_values = [r.or_pct_adr for r in rows if r.or_pct_adr is not None]
    if not or_pct_values:
        print("No or_pct_adr values available for quartiles.")
        return

    cuts = _quartile_bins(or_pct_values)
    bucket_rows: list[tuple[str, dict[str, float | int | None]]] = []
    for minutes in (15, 30):
        by_bucket = {1: [], 2: [], 3: [], 4: []}
        for row in grouped[minutes]:
            if row.or_pct_adr is None:
                continue
            q = _assign_quartile(row.or_pct_adr, cuts)
            by_bucket[q].append(row)
        for q in (1, 2, 3, 4):
            label = f"OR{minutes}-Q{q}"
            bucket_rows.append((label, summarize(by_bucket[q])))

    _print_table("Summary by or_pct_adr quartile", bucket_rows)


if __name__ == "__main__":
    main()
