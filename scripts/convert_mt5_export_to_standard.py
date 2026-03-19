"""Convert MT5 tab-separated export to standardized tick-style schema."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

PIP_SIZE = 0.0001
POINT_SIZE = 0.00001


def _clean_col_name(name: str) -> str:
    cleaned = name.strip()
    if cleaned.startswith("<") and cleaned.endswith(">"):
        cleaned = cleaned[1:-1]
    return cleaned.strip().lower()


def convert_mt5_export_to_standard(in_csv: Path, out_csv: Path) -> int:
    df = pd.read_csv(in_csv, sep="\t")
    df.columns = [_clean_col_name(col) for col in df.columns]

    required = ["date", "time", "open", "high", "low", "close", "tickvol", "spread"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise SystemExit(f"Missing required MT5 columns: {missing}")

    ts = pd.to_datetime(df["date"].astype(str).str.strip() + " " + df["time"].astype(str).str.strip(), errors="coerce")
    if ts.isna().all():
        raise SystemExit("Timestamp parsing failed (all values are NaT).")

    df = df.loc[~ts.isna()].copy()
    ts = ts.loc[~ts.isna()]

    for col in ("open", "high", "low", "close", "tickvol", "spread"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["open", "high", "low", "close", "tickvol", "spread"])

    spread_price = df["spread"] * POINT_SIZE

    out = pd.DataFrame(
        {
            "timestamp": ts.dt.strftime("%Y-%m-%d %H:%M:%S+0000"),
            "bid_open": df["open"],
            "bid_high": df["high"],
            "bid_low": df["low"],
            "bid_close": df["close"],
            "ask_open": df["open"] + spread_price,
            "ask_high": df["high"] + spread_price,
            "ask_low": df["low"] + spread_price,
            "ask_close": df["close"] + spread_price,
            "spread_mean": spread_price,
            "tick_volume": df["tickvol"],
        }
    )

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_csv, index=False)
    return int(len(out))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert MT5 export to standard schema.")
    parser.add_argument("--in_csv", required=True, help="Input MT5 export CSV/TSV.")
    parser.add_argument("--out_csv", required=True, help="Output standard CSV.")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = _parse_args()
    count = convert_mt5_export_to_standard(Path(args.in_csv), Path(args.out_csv))
    logging.info("Saved %d rows to %s", count, args.out_csv)


if __name__ == "__main__":
    main()
