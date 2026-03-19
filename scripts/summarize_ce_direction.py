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


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing file: {DATA_PATH}")

    rows: list[dict[str, float]] = []
    comp_pct_values: list[float] = []

    with DATA_PATH.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            comp_pct = _to_float(row.get("comp_pct_adr", ""))
            exp_up = _to_float(row.get("exp_mfe_up_pips", ""))
            exp_dn = _to_float(row.get("exp_mfe_dn_pips", ""))
            comp_range = _to_float(row.get("comp_range_pips", ""))
            if comp_pct is None or exp_up is None or exp_dn is None or comp_range is None:
                continue
            rows.append(
                {
                    "comp_pct_adr": comp_pct,
                    "exp_up": exp_up,
                    "exp_dn": exp_dn,
                    "comp_range": comp_range,
                }
            )
            comp_pct_values.append(comp_pct)

    if not rows:
        print("No rows available.")
        return

    q1_cut = _percentile(comp_pct_values, 0.25)
    if q1_cut is None:
        print("Unable to compute Q1.")
        return

    filtered = [r for r in rows if r["comp_pct_adr"] <= q1_cut]
    if not filtered:
        print("No rows in Q1.")
        return

    up_dom = sum(1 for r in filtered if r["exp_up"] > r["exp_dn"])
    dn_dom = sum(1 for r in filtered if r["exp_dn"] > r["exp_up"])
    total = len(filtered)

    dominance_ratios: list[float] = []
    dom_over_2x = 0
    for r in filtered:
        dominant = max(r["exp_up"], r["exp_dn"])
        if r["comp_range"] > 0:
            dominance_ratios.append(dominant / r["comp_range"])
        if dominant >= 2.0 * r["comp_range"]:
            dom_over_2x += 1

    avg_dom_ratio = sum(dominance_ratios) / len(dominance_ratios) if dominance_ratios else 0.0
    pct_up = (up_dom / total) * 100.0
    pct_dn = (dn_dom / total) * 100.0
    pct_over_2x = (dom_over_2x / total) * 100.0

    print("Contraction/Expansion Q1 directional summary")
    print(f"Rows: {total}")
    print(f"% days exp_mfe_up > exp_mfe_dn: {pct_up:.2f}%")
    print(f"% days exp_mfe_dn > exp_mfe_up: {pct_dn:.2f}%")
    print(f"Average directional dominance ratio: {avg_dom_ratio:.2f}")
    print(f"% dominant side >= 2x comp_range: {pct_over_2x:.2f}%")


if __name__ == "__main__":
    main()
